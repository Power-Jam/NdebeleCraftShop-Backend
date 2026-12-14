import argparse
from getpass import getpass

from app.database.Database import Database
from app.repository.UserRepository import UserRepository
from app.security.passwords import hash_password


def main() -> int:
    parser = argparse.ArgumentParser(description="Maak lokaal een Basic Auth-admin aan")
    parser.add_argument(
        "--replace", action="store_true", help="Vervang een bestaand adminaccount"
    )
    arguments = parser.parse_args()
    name = input("Naam: ").strip()
    email = input("E-mail (Basic Auth-gebruikersnaam): ").strip()
    password = getpass("Wachtwoord: ")
    confirmation = getpass("Herhaal wachtwoord: ")
    if not name or not email or not password:
        print("Naam, e-mail en wachtwoord zijn verplicht.")
        return 1
    if not email.isascii() or ":" in email or not password.isascii():
        print("Gebruik ASCII-tekens voor e-mail en wachtwoord; e-mail mag geen ':' bevatten.")
        return 1
    if password != confirmation:
        print("De wachtwoorden komen niet overeen.")
        return 1
    try:
        UserRepository(Database()).create_admin(
            name, email, hash_password(password), replace=arguments.replace
        )
    except ValueError:
        print("Dit adminaccount bestaat al. Gebruik --replace om het te vervangen.")
        return 1
    print("Adminaccount opgeslagen. Log in met je e-mail en wachtwoord.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
