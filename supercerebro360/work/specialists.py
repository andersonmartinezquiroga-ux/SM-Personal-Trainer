"""Role routing over the shared WORK executor; not independent agents or user ACLs."""
ROLES = {
    '01': ('Programación y desarrollo', ('static_page','calculator')),
    '02': ('Investigación documental', ('research',)),
    '03': ('Automatización local de misiones', ('static_page','calculator','data_report','research')),
    '04': ('Marketing: páginas estáticas', ('static_page',)),
    '05': ('Negocios: análisis documental y CSV', ('research','data_report')),
    '06': ('Reparación técnica: diagnóstico local', ('workspace_diagnostic',)),
    '07': ('Documentos y administración', ('research','data_report')),
    '08': ('Ingeniería: cálculos y datos', ('calculator','data_report')),
}


def allowed(role):
    if role not in ROLES or not ROLES[role][1]:
        raise ValueError('role unavailable')
    return ROLES[role][1]


def validate_role(role, steps):
    tools=allowed(role)
    if not steps or any(s.get('tool') not in tools for s in steps):
        raise ValueError('tool outside assigned role')


def catalog():
    return [{'id':role,'name':name,'tools':list(tools),
             'status':'manual_diagnostic' if role=='06' else 'limited_capabilities' if tools else 'unavailable'}
            for role,(name,tools) in ROLES.items()]
