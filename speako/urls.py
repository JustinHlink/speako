from django.urls import path
from practice import views, reviewer, curator, analytics

urlpatterns = [
    path('', views.home),
    path('map/', views.map_page),
    path('review/', reviewer.page),
    path('curator/', curator.page),
    path('curator/analytics/', analytics.page),

    path('api/auth/login/', views.api_login),
    path('api/auth/logout/', views.api_logout),
    path('api/auth/register/', views.api_register),

    path('api/lessons/', views.list_lessons),
    path('api/lessons/<int:lesson_id>/', views.get_lesson_detail),

    path('api/status/', views.status),
    path('api/start/', views.start_lesson),
    path('api/transcribe/', views.transcribe_audio),
    path('api/discard/', views.discard_transcript),
    path('api/reply/', views.submit_reply),
    path('api/lesson-help/', views.request_lesson_help),
    path('api/exit/', views.exit_lesson),
    path('api/attempts/<uuid:attempt_id>/summary/', views.get_summary),

    path('api/flag/submit/', views.submit_flag),
    path('api/flag/list/', views.list_flags),
    path('api/flag/review/', views.review_flag),

    path('api/metrics/', views.metrics),

    # curator (US-19)
    path('api/curator/lessons/', curator.lessons),
    path('api/curator/lessons/<int:lesson_id>/', curator.lesson_detail),
    path('api/curator/lessons/<int:lesson_id>/test/', curator.lesson_test),
    path('api/curator/lessons/<int:lesson_id>/test/review/', curator.review_turn),
    path('api/curator/lessons/<int:lesson_id>/publish/', curator.publish),
    
    #US-03
    path('api/curator/analytics/', analytics.stats),
]
