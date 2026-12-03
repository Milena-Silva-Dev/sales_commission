{
    'name': 'Controle de Comissionamento de Vendas',
    'version': '19.0.2.0.0',
    'category': 'Sales/Sales',
    'summary': 'Gestão e cálculo automático de comissões para vendedores',
    'author': 'Milena da Silva',
    
    'depends': ['base', 'sale_management'],
    
    'data': [
        'security/ir.model.access.csv',
        'security/commission_security.xml',
        'data/commission_cron.xml',
        'views/res_users_views.xml',
        'views/commission_views.xml',
        'views/sale_order_views.xml',
        'views/director_dashboard_views.xml',
        'views/commission_batch_views.xml',
        'reports/commission_report.xml',
        'reports/commission_batch_report.xml',
    ],

    'installable': True,
    'application': True,
    'license': 'LGPL-3',
}