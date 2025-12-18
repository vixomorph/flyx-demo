from flask import Blueprint, jsonify, request, session, Response
from routes.auth import login_required, role_required
from models import Task, User, Block, Event
from utils.kpi import calculate_kpis
import csv
import io

api_bp = Blueprint('api', __name__, url_prefix='/api')

@api_bp.route('/kpis')
@login_required
def get_kpis():
    workflow = request.args.get('workflow')
    lead_id = request.args.get('lead_id', type=int)
    tech_id = request.args.get('tech_id', type=int)
    
    kpis = calculate_kpis(workflow_type=workflow, lead_id=lead_id, tech_id=tech_id)
    return jsonify(kpis)

@api_bp.route('/export/tasks')
@login_required
@role_required('admin', 'manager', 'lead')
def export_tasks():
    tasks = Task.query.all()
    
    output = io.StringIO()
    writer = csv.writer(output)
    
    writer.writerow([
        'ID', 'Workflow', 'Status', 'Site', 'Room', 'Complexity',
        'Created By', 'Assigned To', 'Ready At', 'Started At', 
        'Completed At', 'Accepted At', 'Lead Time (hrs)', 
        'Blocked Time (hrs)', 'Flow Efficiency (%)', 
        'Reopened Count', 'Dependency Violation'
    ])
    
    for task in tasks:
        creator = User.query.get(task.created_by)
        assignee = User.query.get(task.assigned_to) if task.assigned_to else None
        
        writer.writerow([
            task.id,
            task.workflow_type,
            task.status,
            task.site,
            task.room,
            task.complexity_level,
            creator.username if creator else '',
            assignee.username if assignee else '',
            task.ready_at.isoformat() if task.ready_at else '',
            task.started_at.isoformat() if task.started_at else '',
            task.completed_at.isoformat() if task.completed_at else '',
            task.accepted_at.isoformat() if task.accepted_at else '',
            task.get_lead_time_hours() or '',
            task.get_blocked_time_hours() or '',
            task.get_flow_efficiency() or '',
            task.reopened_count,
            'Yes' if task.dependency_violation else 'No'
        ])
    
    output.seek(0)
    return Response(
        output.getvalue(),
        mimetype='text/csv',
        headers={'Content-Disposition': 'attachment; filename=tasks_export.csv'}
    )

@api_bp.route('/export/kpis')
@login_required
@role_required('admin', 'manager', 'lead')
def export_kpis():
    kpis = calculate_kpis()
    
    output = io.StringIO()
    writer = csv.writer(output)
    
    writer.writerow(['KPI', 'Value', 'Unit'])
    writer.writerow(['First Time Right Rate', kpis['first_time_right_rate'], '%'])
    writer.writerow(['Average Lead Time', kpis['avg_lead_time'], 'hours'])
    writer.writerow(['Dependency Violation Rate', kpis['dependency_violation_rate'], '%'])
    writer.writerow(['Average Blocked Time', kpis['avg_blocked_time'], 'hours'])
    writer.writerow(['Average Flow Efficiency', kpis['avg_flow_efficiency'], '%'])
    
    output.seek(0)
    return Response(
        output.getvalue(),
        mimetype='text/csv',
        headers={'Content-Disposition': 'attachment; filename=kpi_export.csv'}
    )
