from views import staff_view, supervisor_view, management_view

def staff_view_tab(staff_id):
    # everything you defined in show_dashboard_tab or staff dashboard
    show_dashboard_tab(staff_id)

def supervisor_view_tab(staff_id):
    # supervisor-specific features
    show_supervisor_dashboard(staff_id)

def management_view_tab(staff_id):
    # management-level features
    show_management_dashboard(staff_id)
