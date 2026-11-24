from django.urls import path

from . import views

urlpatterns = [
    path('', views.home, name='pos-home'),
    path('new-sale/', views.new_sale, name='pos-new-sale'),
    path('transactions/', views.transactions, name='pos-transactions'),
    path('search/', views.search, name='pos-search'),
    path('add/', views.add, name='pos-add'),
    path('update/', views.update, name='pos-update'),
    path('clear/', views.clear, name='pos-clear'),
    path('checkout/', views.checkout, name='pos-checkout'),
    path('receipt/<int:pk>/', views.receipt, name='pos-receipt'),
    path('receipt/<int:pk>/pdf/', views.receipt_pdf, name='pos-receipt-pdf'),
]
