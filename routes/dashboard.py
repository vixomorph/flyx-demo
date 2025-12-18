from flask import Blueprint, render_template, session, request, redirect, url_for
from routes.auth import login_required, role_required
from models import Task, User, Block, Event, Skill
from utils.kpi import calculate_kpis, get_chart_data

dashboard_bp = Blueprint('dashboard', __name__)

@dashboard_bp.route('/dashboard')
@login_required
def team_dashboard():
    role = session.get('role')
    if role == 'tech':
        return redirect(url_for('dashboard.my_work'))
    elif role == 'lead':
        return redirect(url_for('dashboard.lead_dashboard'))
    else:
        return redirect(url_for('dashboard.admin_team_dashboard'))

@dashboard_bp.route('/my-work')
@login_required
@role_required('tech')
def my_work():
    user_id = session.get('user_id')
    
    tasks = Task.query.filter_by(assigned_to=user_id).order_by(
        Task.status.desc(),
        Task.ready_at.desc()
    ).all()
    
    wip_count = Task.query.filter(
        Task.assigned_to == user_id,
        Task.status.in_(['In Progress', 'Blocked', 'Rework'])
    ).count()
    
    pending_acceptance = Task.query.filter(
        Task.assigned_to == user_id,
        Task.status == 'Completed'
    ).count()
    
    return render_template('dashboard/my_work.html',
                         tasks=tasks,
                         wip_count=wip_count,
                         pending_acceptance=pending_acceptance)

@dashboard_bp.route('/dashboard/team')
@login_required
@role_required('admin', 'manager')
def admin_team_dashboard():
    workflow_filter = request.args.get('workflow', None)
    kpis = calculate_kpis(workflow_type=workflow_filter)
    chart_data = get_chart_data(workflow_type=workflow_filter)
    workflows = ['Network', 'Optical', 'Rack', 'Power', 'Security']
    
    return render_template('dashboard/team.html', 
                         kpis=kpis, 
                         chart_data=chart_data,
                         workflows=workflows,
                         selected_workflow=workflow_filter)

@dashboard_bp.route('/dashboard/lead')
@login_required
def lead_dashboard():
    role = session.get('role')
    user_id = session.get('user_id')
    
    if role == 'lead':
        lead_id = user_id
    else:
        lead_id = request.args.get('lead_id', type=int)
    
    if role not in ['admin', 'manager', 'lead']:
        return redirect('/dashboard')
    
    kpis = calculate_kpis(lead_id=lead_id)
    chart_data = get_chart_data(lead_id=lead_id)
    
    leads = []
    if role in ['admin', 'manager']:
        leads = User.query.filter_by(role='lead').all()
    
    selected_lead = None
    if lead_id:
        selected_lead = User.query.get(lead_id)
    
    tasks = Task.query.filter_by(created_by=lead_id).order_by(Task.ready_at.desc()).limit(20).all() if lead_id else []
    
    pending_acceptance = 0
    if lead_id:
        pending_acceptance = Task.query.filter(
            Task.created_by == lead_id,
            Task.status == 'Completed'
        ).count()
    
    return render_template('dashboard/lead.html',
                         kpis=kpis,
                         chart_data=chart_data,
                         leads=leads,
                         selected_lead=selected_lead,
                         tasks=tasks,
                         pending_acceptance=pending_acceptance)

@dashboard_bp.route('/dashboard/technician')
@login_required
def technician_dashboard():
    role = session.get('role')
    user_id = session.get('user_id')
    
    if role == 'tech':
        tech_id = user_id
    else:
        tech_id = request.args.get('tech_id', type=int)
    
    kpis = calculate_kpis(tech_id=tech_id)
    chart_data = get_chart_data(tech_id=tech_id)
    
    techs = []
    if role in ['admin', 'manager']:
        techs = User.query.filter_by(role='tech').all()
    
    selected_tech = None
    if tech_id:
        selected_tech = User.query.get(tech_id)
    
    tasks = Task.query.filter_by(assigned_to=tech_id).order_by(Task.ready_at.desc()).limit(20).all() if tech_id else []
    
    return render_template('dashboard/technician.html',
                         kpis=kpis,
                         chart_data=chart_data,
                         techs=techs,
                         selected_tech=selected_tech,
                         tasks=tasks)
