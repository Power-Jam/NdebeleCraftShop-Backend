from app.database.Database import Database
from app.domain.User import User


class UserRepository:
    def __init__(self, database: Database) -> None:
        self._database = database

    def get_user_by_email(self, email: str) -> User | None:
        with self._database.connect() as connection:
            row = connection.execute(
                "SELECT id, name, email, password_hash FROM users WHERE email = ?",
                (email,),
            ).fetchone()
        if row is None:
            return None
        return User(id=row[0], name=row[1], email=row[2], password_hash=row[3])

    def create_admin(
        self, name: str, email: str, password_hash: str, *, replace: bool = False
    ) -> User:
        with self._database.transaction() as connection:
            statement = "INSERT INTO users (name, email, password_hash) VALUES (?, ?, ?)"
            if replace:
                statement += (
                    " ON CONFLICT(email) DO UPDATE SET "
                    "name = excluded.name, password_hash = excluded.password_hash"
                )
            else:
                statement += " ON CONFLICT(email) DO NOTHING"
            result = connection.execute(statement, (name, email, password_hash))
            if result.rowcount == 0:
                raise ValueError("Dit adminaccount bestaat al")
            row = connection.execute(
                "SELECT id, name, email, password_hash FROM users WHERE email = ?",
                (email,),
            ).fetchone()
            if row is None:
                raise RuntimeError("Adminaccount werd niet opgeslagen")
            return User(id=row[0], name=row[1], email=row[2], password_hash=row[3])
