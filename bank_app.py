"""A command-line banking app. Run it with:  python bank_app.py"""
import hashlib
import hmac
import os
import sqlite3
import time
from decimal import Decimal, InvalidOperation
from getpass import getpass

from database import Database

MAX_ATTEMPTS = 3
LOCK_SECONDS = 60


class BankError(Exception):
    """A problem we can explain to the user, like a low balance."""


def rupees(paise):
    return f"Rs. {paise / 100:,.2f}"


def to_paise(text):
    try:
        amount = Decimal(text.strip())
    except InvalidOperation:
        raise BankError("Please enter a number.")
    if not amount.is_finite() or not 0 < amount <= 10_000_000:
        raise BankError("Amount must be more than 0 and at most 1,00,00,000.")
    if amount != round(amount, 2):
        raise BankError("Use at most 2 decimal places.")
    return int(amount * 100)


def hash_password(password, salt):
    # Deliberately slow, so that guessing passwords is hard
    return hashlib.pbkdf2_hmac("sha256", password.encode(), salt, 600_000)


# ---------- account classes (inheritance) ----------
class Account:
    lowest_balance = 0  # in paise; child classes change this

    def __init__(self, number, balance):
        self.number = number
        self._balance = balance  # changed only through the methods below

    @property
    def balance(self):
        return self._balance

    def deposit(self, amount):
        self._balance += amount

    def withdraw(self, amount):
        if self._balance - amount < self.lowest_balance:
            raise BankError(
                f"Not allowed: balance cannot go below {rupees(self.lowest_balance)}.")
        self._balance -= amount


class SavingsAccount(Account):
    lowest_balance = 500_00  # must keep Rs. 500


class CurrentAccount(Account):
    lowest_balance = -5000_00  # overdraft of Rs. 5,000

    def withdraw(self, amount):  # method overriding
        super().withdraw(amount)
        if self._balance < 0:
            print("Note: you are now using your overdraft.")


ACCOUNT_TYPES = {"savings": SavingsAccount, "current": CurrentAccount}


# ---------- the bank: rules and security ----------
class Bank:
    def __init__(self, db):
        self.db = db
        self.user = None  # the logged-in user

    def register(self, username, password):
        username = username.strip().lower()
        if not (3 <= len(username) <= 20 and username.isalnum()):
            raise BankError("Username must be 3 to 20 letters or numbers.")
        self._check_new_password(password)
        salt = os.urandom(16)  # a different random salt for every user
        try:
            self.db.add_user(username, hash_password(password, salt), salt)
        except sqlite3.IntegrityError:
            raise BankError("That username is already taken.")

    def login(self, username, password):
        user = self.db.get_user(username.strip().lower())
        if user is None:
            raise BankError("Wrong username or password.")
        wait = user["locked_until"] - time.time()
        if wait > 0:
            raise BankError(f"Account locked. Try again in {int(wait) + 1} seconds.")

        if not self._password_matches(user, password):
            attempts = user["failed_attempts"] + 1
            if attempts >= MAX_ATTEMPTS:
                self.db.set_login_state(user["id"], 0, time.time() + LOCK_SECONDS)
                raise BankError(f"Too many wrong attempts. Locked for {LOCK_SECONDS} seconds.")
            self.db.set_login_state(user["id"], attempts, 0)
            raise BankError("Wrong username or password.")

        self.db.set_login_state(user["id"], 0, 0)
        self.user = user

    def logout(self):
        self.user = None

    def change_password(self, old, new):
        user = self.db.get_user(self.user["username"])
        if not self._password_matches(user, old):
            raise BankError("Your current password is wrong.")
        self._check_new_password(new)
        salt = os.urandom(16)
        self.db.set_password(user["id"], hash_password(new, salt), salt)

    def open_account(self, account_type, first_deposit):
        if account_type not in ACCOUNT_TYPES:
            raise BankError("Type must be savings or current.")
        minimum = max(ACCOUNT_TYPES[account_type].lowest_balance, 0)
        if first_deposit < minimum:
            raise BankError(f"First deposit must be at least {rupees(minimum)}.")
        with self.db.transaction():
            number = self.db.add_account(self.user["id"], account_type)
            self.db.save_balance(number, first_deposit, "opening deposit", first_deposit)
        return number

    def my_accounts(self):
        return self.db.get_user_accounts(self.user["id"])

    def deposit(self, number, amount):
        with self.db.transaction():
            account = self._my_account(number)
            account.deposit(amount)
            self.db.save_balance(number, account.balance, "deposit", amount)

    def withdraw(self, number, amount):
        with self.db.transaction():
            account = self._my_account(number)
            account.withdraw(amount)
            self.db.save_balance(number, account.balance, "withdrawal", -amount)

    def transfer(self, from_number, to_number, amount):
        if from_number == to_number:
            raise BankError("Choose two different accounts.")
        with self.db.transaction():  # both sides are saved, or neither
            source = self._my_account(from_number)
            row = self.db.get_account(to_number)  # may belong to someone else
            if row is None:
                raise BankError("The receiving account does not exist.")
            target = ACCOUNT_TYPES[row["type"]](row["id"], row["balance"])
            source.withdraw(amount)
            target.deposit(amount)
            self.db.save_balance(from_number, source.balance, f"sent to {to_number}", -amount)
            self.db.save_balance(to_number, target.balance, f"got from {from_number}", amount)

    def history(self, number):
        self._my_account(number)  # ownership check
        return self.db.get_history(number)

    # ---------- helpers ----------
    def _my_account(self, number):
        row = self.db.get_account(number)
        if row is None or row["user_id"] != self.user["id"]:
            raise BankError("You have no account with that number.")
        return ACCOUNT_TYPES[row["type"]](row["id"], row["balance"])

    def _password_matches(self, user, password):
        return hmac.compare_digest(
            user["password_hash"], hash_password(password, user["salt"]))

    def _check_new_password(self, password):
        if (len(password) < 8 or not any(c.isalpha() for c in password)
                or not any(c.isdigit() for c in password)):
            raise BankError("Password needs 8+ characters with a letter and a number.")


# ---------- menus ----------
def ask_number(prompt):
    text = input(prompt).strip()
    if not (text.isdecimal() and len(text) <= 9):
        raise BankError("Account number must be a number.")
    return int(text)


def start_menu(bank):
    print("\n=== Bank ===\n1. Register\n2. Login\n0. Exit")
    choice = input("Choose: ").strip()
    if choice == "1":
        username = input("Username: ")
        password = getpass("Password (hidden): ")
        if password != getpass("Repeat password: "):
            raise BankError("Passwords do not match.")
        bank.register(username, password)
        print("Registered. You can log in now.")
    elif choice == "2":
        bank.login(input("Username: "), getpass("Password (hidden): "))
        print(f"Welcome, {bank.user['username']}!")
    elif choice == "0":
        return False
    else:
        print("Invalid choice.")
    return True


def user_menu(bank):
    has_account = bool(bank.my_accounts())
    if not has_account:
        print("\nYou don't have a bank account yet. Choose 1 to open one first.")
    print("\n1. Open account    2. My accounts     3. Deposit\n"
          "4. Withdraw        5. Transfer        6. History\n"
          "7. Change password 0. Logout")
    choice = input("Choose: ").strip()
    if not has_account and choice in ("2", "3", "4", "5", "6"):
        raise BankError("Please open an account first (option 1).")
    if choice == "1":
        kind = input("Type (savings/current): ").strip().lower()
        number = bank.open_account(kind, to_paise(input("First deposit: ")))
        print(f"Account opened. Your account number is {number}.")
    elif choice == "2":
        for row in bank.my_accounts():
            print(f"No. {row['id']} | {row['type']} | {rupees(row['balance'])}")
    elif choice == "3":
        bank.deposit(ask_number("Account number: "), to_paise(input("Amount: ")))
        print("Deposit successful.")
    elif choice == "4":
        bank.withdraw(ask_number("Account number: "), to_paise(input("Amount: ")))
        print("Withdrawal successful.")
    elif choice == "5":
        bank.transfer(ask_number("From account: "), ask_number("To account: "),
                      to_paise(input("Amount: ")))
        print("Transfer successful.")
    elif choice == "6":
        for row in bank.history(ask_number("Account number: ")):
            print(f"{row['created_at']} | {row['kind']} | {rupees(row['amount'])} "
                  f"| balance {rupees(row['balance_after'])}")
    elif choice == "7":
        bank.change_password(getpass("Current password: "), getpass("New password: "))
        print("Password changed.")
    elif choice == "0":
        bank.logout()
        print("Logged out.")
    else:
        print("Invalid choice.")


def main():
    db = Database()
    bank = Bank(db)
    try:
        running = True
        while running:
            try:
                if bank.user is None:
                    running = start_menu(bank)
                else:
                    user_menu(bank)
            except BankError as error:
                print(f"Error: {error}")
    except (KeyboardInterrupt, EOFError):
        print()
    finally:
        db.close()
        print("Goodbye!")


if __name__ == "__main__":
    main()
