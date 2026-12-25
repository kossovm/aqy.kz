"""python -m app.cli hash: спрашивает пароль и печатает строку для ADMIN_PASSWORD_HASH."""
import getpass
import sys


def main() -> None:
    if sys.argv[1:] != ["hash"]:
        sys.exit(__doc__)
    if sys.stdin.isatty():
        password = getpass.getpass("Пароль (не короче 10 знаков): ")
        if password != getpass.getpass("Ещё раз: "):
            sys.exit("Пароли не совпали.")
    else:
        password = sys.stdin.readline().rstrip("\n")
    if len(password) < 10:
        sys.exit("Слишком короткий: нужно не меньше 10 знаков.")
    from .security import make_hash

    print(make_hash(password))


if __name__ == "__main__":
    main()
