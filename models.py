from datetime import datetime
from extensions import db
from werkzeug.security import generate_password_hash, check_password_hash

class User(db.Model):
    __tablename__ = 'users'
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False)
    full_name = db.Column(db.String(120), nullable=False)
    role = db.Column(db.String(20), nullable=False)
    password_hash = db.Column(db.String(256), nullable=False)
    
    technician_skills = db.relationship('TechnicianSkill', backref='user', lazy=True)
    created_tasks = db.relationship('Task', backref='creator', lazy=True, foreign_keys='Task.created_by')
    assigned_tasks = db.relationship('Task', backref='assignee', lazy=True, foreign_keys='Task.assigned_to')
    
    def set_password(self, password):
        self.password_hash = generate_password_hash(password)
    
    def check_password(self, password):
        return check_password_hash(self.password_hash, password)
    
    def get_active_task_count(self):
        return Task.query.filter(
            Task.assigned_to == self.id,
            Task.status.in_(['In Progress', 'Blocked', 'Rework'])
        ).count()

class Skill(db.Model):
    __tablename__ = 'skills'
    id = db.Column(db.Integer, primary_key=True)
    skill_name = db.Column(db.String(100), nullable=False)
    category = db.Column(db.String(50), nullable=False)
    complexity_level = db.Column(db.Integer, nullable=False)
    
    technician_skills = db.relationship('TechnicianSkill', backref='skill', lazy=True)

class TechnicianSkill(db.Model):
    __tablename__ = 'technician_skills'
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    skill_id = db.Column(db.Integer, db.ForeignKey('skills.id'), nullable=False)
    proficiency_level = db.Column(db.Integer, nullable=False)
    last_used_date = db.Column(db.DateTime, nullable=True)

class Task(db.Model):
    __tablename__ = 'tasks'
    id = db.Column(db.Integer, primary_key=True)
    created_by = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    assigned_to = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=True)
    workflow_type = db.Column(db.String(50), nullable=False)
    skill_required = db.Column(db.Integer, db.ForeignKey('skills.id'), nullable=False)
    complexity_level = db.Column(db.Integer, nullable=False)
    site = db.Column(db.String(100), nullable=False)
    room = db.Column(db.String(100), nullable=False)
    status = db.Column(db.String(50), default='New')
    ready_at = db.Column(db.DateTime, nullable=True)
    started_at = db.Column(db.DateTime, nullable=True)
    completed_at = db.Column(db.DateTime, nullable=True)
    accepted_at = db.Column(db.DateTime, nullable=True)
    reopened_count = db.Column(db.Integer, default=0)
    dependency_gate_passed = db.Column(db.Boolean, default=False)
    dependency_violation = db.Column(db.Boolean, default=False)
    wip_slot_required = db.Column(db.Boolean, default=True)
    notes = db.Column(db.Text, nullable=True)
    needs_escalation = db.Column(db.Boolean, default=False)
    
    dependencies = db.relationship('TaskDependency', backref='task', lazy=True, cascade='all, delete-orphan')
    blocks = db.relationship('Block', backref='task', lazy=True, cascade='all, delete-orphan')
    events = db.relationship('Event', backref='task', lazy=True, cascade='all, delete-orphan')
    required_skill = db.relationship('Skill', backref='tasks_requiring', lazy=True)
    
    def get_lead_time_hours(self):
        if self.accepted_at and self.ready_at:
            delta = self.accepted_at - self.ready_at
            return round(delta.total_seconds() / 3600, 2)
        return None
    
    def get_blocked_time_hours(self):
        total_seconds = 0
        for block in self.blocks:
            if block.blocked_end:
                delta = block.blocked_end - block.blocked_start
                total_seconds += delta.total_seconds()
            elif self.status == 'Blocked':
                delta = datetime.utcnow() - block.blocked_start
                total_seconds += delta.total_seconds()
        return round(total_seconds / 3600, 2)
    
    def get_value_add_time_hours(self):
        if self.completed_at and self.started_at:
            total_time = (self.completed_at - self.started_at).total_seconds()
            blocked_time = self.get_blocked_time_hours() * 3600
            value_add = max(0, total_time - blocked_time)
            return round(value_add / 3600, 2)
        return None
    
    def get_flow_efficiency(self):
        lead_time = self.get_lead_time_hours()
        value_add = self.get_value_add_time_hours()
        if lead_time and value_add and lead_time > 0:
            return round((value_add / lead_time) * 100, 1)
        return None
    
    def check_dependencies_met(self):
        required_deps = TaskDependency.query.filter_by(task_id=self.id, is_required=True).all()
        for dep in required_deps:
            if not dep.is_met:
                return False
        return True

class TaskDependency(db.Model):
    __tablename__ = 'task_dependencies'
    id = db.Column(db.Integer, primary_key=True)
    task_id = db.Column(db.Integer, db.ForeignKey('tasks.id'), nullable=False)
    dependency_name = db.Column(db.String(200), nullable=False)
    dependency_type = db.Column(db.String(50), nullable=False)
    is_required = db.Column(db.Boolean, default=True)
    is_met = db.Column(db.Boolean, default=False)
    met_at = db.Column(db.DateTime, nullable=True)

class Block(db.Model):
    __tablename__ = 'blocks'
    id = db.Column(db.Integer, primary_key=True)
    task_id = db.Column(db.Integer, db.ForeignKey('tasks.id'), nullable=False)
    blocked_reason = db.Column(db.String(50), nullable=False)
    blocked_start = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)
    blocked_end = db.Column(db.DateTime, nullable=True)

class Event(db.Model):
    __tablename__ = 'events'
    id = db.Column(db.Integer, primary_key=True)
    task_id = db.Column(db.Integer, db.ForeignKey('tasks.id'), nullable=False)
    event_type = db.Column(db.String(50), nullable=False)
    event_time = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)
    actor_user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=True)
    payload_json = db.Column(db.Text, nullable=True)
    
    actor = db.relationship('User', backref='events', lazy=True)
