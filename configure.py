#!/usr/bin/env python3
"""Create a private configuration; never install software or overwrite secrets."""
import argparse
import os
from pathlib import Path
import re
import secrets
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError


def configuration(domain, email, timezone, version):
    domain = domain.lower()
    labels = domain.split('.')
    if len(domain) > 253 or len(labels) < 2 or labels[-1].isdigit() or any(
        not re.fullmatch(r'[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?', label)
        for label in labels
    ):
        raise ValueError('Use a DNS hostname without a scheme, path, port or wildcard.')
    if not re.fullmatch(r'[A-Za-z0-9.!%+_-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,63}', email):
        raise ValueError('Use a plain ACME contact email address.')
    if not re.fullmatch(r'[A-Za-z0-9_+-]+(?:/[A-Za-z0-9_+-]+)*', timezone):
        raise ValueError('Use an IANA timezone name, for example Europe/Moscow or UTC.')
    try:
        ZoneInfo(timezone)
    except ZoneInfoNotFoundError:
        raise ValueError('Unknown IANA timezone name.') from None
    if not re.fullmatch(r'\d+\.\d+\.\d+', version):
        raise ValueError('Use an explicit stable version number, not latest or beta.')
    return {
        'N8N_VERSION': version,
        'N8N_DOMAIN': domain,
        'ACME_EMAIL': email,
        'TIMEZONE': timezone,
        'POSTGRES_ADMIN_PASSWORD': secrets.token_hex(32),
        'N8N_DATABASE_PASSWORD': secrets.token_hex(32),
        'N8N_ENCRYPTION_KEY': secrets.token_hex(32),
    }


def write_configuration(directory, values):
    target = Path(directory) / '.env'
    descriptor = os.open(str(target), os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(descriptor, 'w') as output:
        output.write(''.join(key + '=' + value + '\n' for key, value in values.items()))
    return target


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--domain', required=True)
    parser.add_argument('--email', required=True)
    parser.add_argument('--timezone', default='Europe/Moscow')
    parser.add_argument('--version', default='2.48.4')
    args = parser.parse_args()
    try:
        values = configuration(args.domain, args.email, args.timezone, args.version)
        write_configuration(Path(__file__).resolve().parent, values)
    except FileExistsError:
        parser.exit(1, '.env already exists; preserved unchanged. Do not replace a live encryption key.\n')
    except ValueError as error:
        parser.exit(1, str(error) + '\n')
    print('Created .env with fresh secrets and mode 600. No service was started.')
    print('Continue with README.ru.md or README.en.md. Keep .env out of version control.')


if __name__ == '__main__':
    main()
