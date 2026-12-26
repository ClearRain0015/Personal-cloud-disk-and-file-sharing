from django.urls import path

from . import views


app_name = 'game'
urlpatterns = [
    path('', views.index, name='index'),
    path('play/', views.play, name='play'),
    path('start/', views.start, name='start'),
    path('advance/', views.advance, name='advance'),
    path('settle/', views.settle, name='settle'),
    path('trade/', views.trade, name='trade'),
    path('alias/', views.alias, name='alias'),
]
