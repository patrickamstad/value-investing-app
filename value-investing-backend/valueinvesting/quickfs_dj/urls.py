from django.urls import path
from . import views

urlpatterns = [
    path("<str:qfs_symbol>/export/excel/", views.CompanyExcelExportAPIView.as_view(), name="company_excel_export"),
]
