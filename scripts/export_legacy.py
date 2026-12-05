"""Local-only export of records from the former single-user application."""
import argparse
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import backend


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--output', type=Path, default=backend.DB_PATH.parent / 'legacy-export')
    args = parser.parse_args()
    # Running this command can migrate the schema, so stop older app versions first.
    with backend.connect() as db:
        ids = [row['id'] for row in db.execute("SELECT id FROM sessions WHERE owner='legacy-local'")]
    args.output.mkdir(parents=True, exist_ok=True)
    for sid in ids:
        record = backend.get_session(sid, owner='legacy-local')
        (args.output / f'{sid}.txt').write_text(backend.summary(record), encoding='utf-8')
    print(f'Exported {len(ids)} legacy records to {args.output}. Keep these files private.')


if __name__ == '__main__':
    main()
