from models import Task, Event, Block
from sqlalchemy import func
from datetime import datetime, timedelta
from collections import defaultdict

def calculate_kpis(workflow_type=None, lead_id=None, tech_id=None):
    query = Task.query
    
    if workflow_type:
        query = query.filter_by(workflow_type=workflow_type)
    if lead_id:
        query = query.filter_by(created_by=lead_id)
    if tech_id:
        query = query.filter_by(assigned_to=tech_id)
    
    all_tasks = query.all()
    
    accepted_tasks = [t for t in all_tasks if t.accepted_at]
    first_time_right = [t for t in accepted_tasks if t.reopened_count == 0]
    first_time_right_rate = (len(first_time_right) / len(accepted_tasks) * 100) if accepted_tasks else 0
    
    lead_times = [t.get_lead_time_hours() for t in accepted_tasks if t.get_lead_time_hours() is not None]
    avg_lead_time = sum(lead_times) / len(lead_times) if lead_times else 0
    
    started_tasks = [t for t in all_tasks if t.started_at]
    violated_tasks = [t for t in started_tasks if t.dependency_violation]
    dependency_violation_rate = (len(violated_tasks) / len(started_tasks) * 100) if started_tasks else 0
    
    rework_by_workflow = defaultdict(lambda: {'rework_count': 0, 'total_count': 0})
    for task in all_tasks:
        rework_by_workflow[task.workflow_type]['total_count'] += 1
        if task.reopened_count > 0:
            rework_by_workflow[task.workflow_type]['rework_count'] += task.reopened_count
    
    rework_per_10 = {}
    for wf, data in rework_by_workflow.items():
        if data['total_count'] > 0:
            rework_per_10[wf] = round((data['rework_count'] / data['total_count']) * 10, 2)
        else:
            rework_per_10[wf] = 0
    
    blocked_times = [t.get_blocked_time_hours() for t in all_tasks]
    avg_blocked_time = sum(blocked_times) / len(blocked_times) if blocked_times else 0
    
    flow_efficiencies = [t.get_flow_efficiency() for t in all_tasks if t.get_flow_efficiency() is not None]
    avg_flow_efficiency = sum(flow_efficiencies) / len(flow_efficiencies) if flow_efficiencies else 0
    
    anomaly_tasks = [t for t in all_tasks if t.timing_anomaly_flag]
    timing_anomaly_rate = (len(anomaly_tasks) / len(all_tasks) * 100) if all_tasks else 0
    
    return {
        'first_time_right_rate': round(first_time_right_rate, 1),
        'avg_lead_time': round(avg_lead_time, 1),
        'dependency_violation_rate': round(dependency_violation_rate, 1),
        'rework_per_10_by_workflow': rework_per_10,
        'avg_blocked_time': round(avg_blocked_time, 1),
        'avg_flow_efficiency': round(avg_flow_efficiency, 1),
        'timing_anomaly_rate': round(timing_anomaly_rate, 1),
        'anomaly_count': len(anomaly_tasks),
        'total_tasks': len(all_tasks),
        'accepted_tasks': len(accepted_tasks),
        'started_tasks': len(started_tasks)
    }

def get_chart_data(workflow_type=None, lead_id=None, tech_id=None):
    query = Task.query
    
    if workflow_type:
        query = query.filter_by(workflow_type=workflow_type)
    if lead_id:
        query = query.filter_by(created_by=lead_id)
    if tech_id:
        query = query.filter_by(assigned_to=tech_id)
    
    tasks = query.all()
    
    lead_time_by_day = defaultdict(list)
    for task in tasks:
        if task.accepted_at and task.ready_at:
            lead_time = task.get_lead_time_hours()
            if lead_time is not None:
                day = task.accepted_at.strftime('%Y-%m-%d')
                lead_time_by_day[day].append(lead_time)
    
    lead_time_trend = []
    for day in sorted(lead_time_by_day.keys()):
        times = lead_time_by_day[day]
        avg = sum(times) / len(times) if times else 0
        lead_time_trend.append({'date': day, 'avg_lead_time': round(avg, 1)})
    
    block_reasons = defaultdict(int)
    for task in tasks:
        for block in task.blocks:
            block_reasons[block.blocked_reason] += 1
    
    rework_by_workflow = defaultdict(int)
    for task in tasks:
        if task.reopened_count > 0:
            rework_by_workflow[task.workflow_type] += task.reopened_count
    
    violation_by_day = defaultdict(lambda: {'violations': 0, 'total': 0})
    for task in tasks:
        if task.started_at:
            day = task.started_at.strftime('%Y-%m-%d')
            violation_by_day[day]['total'] += 1
            if task.dependency_violation:
                violation_by_day[day]['violations'] += 1
    
    violation_trend = []
    for day in sorted(violation_by_day.keys()):
        data = violation_by_day[day]
        rate = (data['violations'] / data['total'] * 100) if data['total'] > 0 else 0
        violation_trend.append({'date': day, 'rate': round(rate, 1)})
    
    flow_by_workflow = defaultdict(list)
    for task in tasks:
        fe = task.get_flow_efficiency()
        if fe:
            flow_by_workflow[task.workflow_type].append(fe)
    
    flow_efficiency_by_workflow = {}
    for wf, efficiencies in flow_by_workflow.items():
        flow_efficiency_by_workflow[wf] = round(sum(efficiencies) / len(efficiencies), 1) if efficiencies else 0
    
    anomaly_by_day = defaultdict(lambda: {'anomalies': 0, 'total': 0})
    for task in tasks:
        ref_date = task.accepted_at or task.completed_at or task.started_at or task.ready_at
        if ref_date:
            day = ref_date.strftime('%Y-%m-%d')
            anomaly_by_day[day]['total'] += 1
            if task.timing_anomaly_flag:
                anomaly_by_day[day]['anomalies'] += 1
    
    anomaly_trend = []
    for day in sorted(anomaly_by_day.keys()):
        data = anomaly_by_day[day]
        rate = (data['anomalies'] / data['total'] * 100) if data['total'] > 0 else 0
        anomaly_trend.append({'date': day, 'rate': round(rate, 1), 'count': data['anomalies']})
    
    return {
        'lead_time_trend': lead_time_trend,
        'block_reasons': dict(block_reasons),
        'rework_by_workflow': dict(rework_by_workflow),
        'violation_trend': violation_trend,
        'flow_efficiency_by_workflow': flow_efficiency_by_workflow,
        'anomaly_trend': anomaly_trend
    }
