"""Build a source-only upload bundle. Never include data, secrets or caches."""
from pathlib import Path
import zipfile

ROOT = Path(__file__).resolve().parents[1]
FILES = ['.gitignore', '.env.example', 'README.md', 'DEPLOY.md', 'render.yaml',
         'requirements.txt', 'backend.py', 'server.py', 'localization.py', 'policies.json',
         'pythonanywhere_wsgi.py', 'DEPLOY_PYTHONANYWHERE.md', 'documents.py', 'document_reviews.py', 'ai_service.py', 'local_config.py',
         'examples/校园创新项目申请指南_上传示例.txt', 'examples/示例文档使用说明.txt',
         'examples/campus_innovation_project_guide_en.txt', 'examples/example_walkthrough_en.txt']
FOLDERS = ['static', 'scripts', 'tests', 'docs']


def main():
    destination = ROOT / 'dist' / 'policy-assist-deploy.zip'
    destination.parent.mkdir(exist_ok=True)
    files = [ROOT / name for name in FILES]
    for directory in FOLDERS:
        files.extend(path for path in (ROOT / directory).rglob('*')
                     if path.is_file() and path.suffix in {'.py', '.html', '.css', '.js', '.json', '.md'}
                     and '__pycache__' not in path.parts)
    with zipfile.ZipFile(destination, 'w', zipfile.ZIP_DEFLATED) as archive:
        for path in sorted(files):
            archive.write(path, path.relative_to(ROOT))
    print(f'Created {destination} ({len(files)} source files; no personal data or secrets)')


if __name__ == '__main__':
    main()
