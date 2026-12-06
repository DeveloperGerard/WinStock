"""
URL configuration for winstock_project project.

The `urlpatterns` list routes URLs to views. For more information please see:
    https://docs.djangoproject.com/en/6.1/topics/http/urls/
Examples:
Function views
    1. Add an import:  from my_app import views
    2. Add a URL to urlpatterns:  path('', views.home, name='home')
Class-based views
    1. Add an import:  from other_app.views import Home
    2. Add a URL to urlpatterns:  path('', Home.as_view(), name='home')
Including another URLconf
    1. Import the include() function: from django.urls import include, path
    2. Add a URL to urlpatterns:  path('blog/', include('blog.urls'))
"""
from django.contrib import admin
from django.urls import path,include
from . import pwa_views

handler403 = "winstock_project.views.permission_denied"

urlpatterns = [
    path('admin/', admin.site.urls),
    path('service-worker.js', pwa_views.service_worker, name='service_worker'),
    path('ping/', pwa_views.ping, name='ping'),
    path('',include("apps.funcionarios.urls")),
    path('insumos/',include("apps.insumos.urls")),
    path('reportes/',include("apps.reportes.urls")),
    path('notificaciones/', include('apps.inventarios.urls')),
    path('alimentos/', include("apps.alimentos.urls")),
    path('ganado/', include('apps.lotes_ganado.urls')),
    path('raciones/', include('apps.raciones.urls')),
]
