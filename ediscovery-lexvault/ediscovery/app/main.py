import os
from flask import Flask
from .database import db
from .search import init_search
from .routes import register_routes

def create_app():
    app = Flask(__name__,
                template_folder='../templates',
                static_folder='../static')

    app.config['SECRET_KEY'] = os.environ.get('SECRET_KEY', 'dev-key')
    app.config['SQLALCHEMY_DATABASE_URI'] = os.environ.get(
        'DATABASE_URL', 'postgresql://ediscovery:changeme123@localhost:5432/ediscovery')
    app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
    app.config['UPLOAD_FOLDER'] = os.environ.get('UPLOAD_FOLDER', '/data/uploads')
    app.config['PROCESSED_FOLDER'] = os.environ.get('PROCESSED_FOLDER', '/data/processed')
    app.config['EXPORT_FOLDER'] = os.environ.get('EXPORT_FOLDER', '/data/exports')
    app.config['MAX_CONTENT_LENGTH'] = int(os.environ.get('MAX_CONTENT_LENGTH', 524288000))
    app.config['OPENSEARCH_URL'] = os.environ.get('OPENSEARCH_URL', 'http://localhost:9200')

    # Ensure data directories exist
    for folder in [app.config['UPLOAD_FOLDER'], app.config['PROCESSED_FOLDER'], app.config['EXPORT_FOLDER']]:
        os.makedirs(folder, exist_ok=True)

    db.init_app(app)
    
    with app.app_context():
        init_search(app.config['OPENSEARCH_URL'])
        register_routes(app)

    return app

app = create_app()
