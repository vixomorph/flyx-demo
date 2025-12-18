import os
from flask import Flask, redirect, url_for, session
from datetime import timedelta
from extensions import db

def create_app():
    app = Flask(__name__)
    app.config['SECRET_KEY'] = os.environ.get('SESSION_SECRET', 'dev-secret-key-change-in-prod')
    app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///flyx_demo.db'
    app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
    app.config['PERMANENT_SESSION_LIFETIME'] = timedelta(hours=24)
    
    db.init_app(app)
    
    from routes.auth import auth_bp
    from routes.dashboard import dashboard_bp
    from routes.tasks import tasks_bp
    from routes.simulation import simulation_bp
    from routes.admin import admin_bp
    from routes.api import api_bp
    from routes.task_api import task_api_bp
    
    app.register_blueprint(auth_bp)
    app.register_blueprint(dashboard_bp)
    app.register_blueprint(tasks_bp)
    app.register_blueprint(simulation_bp)
    app.register_blueprint(admin_bp)
    app.register_blueprint(api_bp)
    app.register_blueprint(task_api_bp)
    
    @app.route('/')
    def index():
        if 'user_id' in session:
            return redirect(url_for('dashboard.team_dashboard'))
        return redirect(url_for('auth.login'))
    
    with app.app_context():
        import models
        db.create_all()
        from seed import seed_database
        seed_database()
    
    return app

if __name__ == '__main__':
    app = create_app()
    app.run(host='0.0.0.0', port=5000, debug=True)
