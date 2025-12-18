import random
from datetime import datetime, timedelta

def seed_database():
    from extensions import db
    from models import User, Skill, TechnicianSkill
    
    if User.query.first() is not None:
        return
    
    admin = User(username='admin', full_name='System Administrator', role='admin')
    admin.set_password('admin123')
    db.session.add(admin)
    
    managers = []
    for i in range(1, 3):
        mgr = User(username=f'mgr{i}', full_name=f'Manager {i}', role='manager')
        mgr.set_password('password123')
        managers.append(mgr)
        db.session.add(mgr)
    
    leads = []
    for i in range(1, 19):
        lead = User(username=f'lead{i:02d}', full_name=f'Build Lead {i}', role='lead')
        lead.set_password('password123')
        leads.append(lead)
        db.session.add(lead)
    
    techs = []
    for i in range(1, 23):
        tech = User(username=f'tech{i:02d}', full_name=f'Technician {i}', role='tech')
        tech.set_password('password123')
        techs.append(tech)
        db.session.add(tech)
    
    db.session.commit()
    
    skill_data = {
        'Network': [
            ('Cable Routing', 2), ('Patch Panel Installation', 3), ('Switch Configuration', 4),
            ('Router Setup', 4), ('Network Testing', 3), ('Fiber Termination', 5),
            ('VLAN Configuration', 4), ('IP Address Management', 3)
        ],
        'Optical': [
            ('Fiber Splicing', 5), ('OTDR Testing', 4), ('Connector Polishing', 3),
            ('Cable Pulling', 2), ('Tray Installation', 2), ('Fusion Splicing', 5),
            ('MPO Connectivity', 4), ('Light Level Testing', 3)
        ],
        'Rack': [
            ('Server Mounting', 2), ('Cable Management', 3), ('PDU Installation', 3),
            ('Labeling', 1), ('Rack Assembly', 2), ('Equipment Inventory', 2),
            ('Blanking Panel Install', 1), ('Rail Kit Assembly', 3)
        ],
        'Power': [
            ('PDU Wiring', 4), ('UPS Installation', 5), ('Breaker Panel Work', 5),
            ('Power Testing', 3), ('Generator Connection', 5), ('Load Balancing', 4),
            ('Grounding Installation', 4), ('Power Monitoring Setup', 3)
        ],
        'Security': [
            ('Access Control Setup', 4), ('Camera Installation', 3), ('Biometric Config', 4),
            ('Alarm System Setup', 4), ('Badge Reader Install', 3), ('Security Testing', 3),
            ('Monitoring Integration', 4), ('Physical Security Audit', 3)
        ]
    }
    
    skills = []
    for category, skill_list in skill_data.items():
        for skill_name, complexity in skill_list:
            skill = Skill(skill_name=skill_name, category=category, complexity_level=complexity)
            skills.append(skill)
            db.session.add(skill)
    
    db.session.commit()
    
    for tech in techs:
        num_skills = random.randint(8, 12)
        selected_skills = random.sample(skills, num_skills)
        
        for skill in selected_skills:
            proficiency_weights = [1, 2, 3, 3, 4, 4, 4, 5, 5, 3]
            proficiency = random.choice(proficiency_weights)
            proficiency = min(proficiency, skill.complexity_level + 1)
            
            days_ago = random.randint(0, 120)
            last_used = datetime.utcnow() - timedelta(days=days_ago)
            
            tech_skill = TechnicianSkill(
                user_id=tech.id,
                skill_id=skill.id,
                proficiency_level=proficiency,
                last_used_date=last_used
            )
            db.session.add(tech_skill)
    
    db.session.commit()
    print("Database seeded successfully!")
