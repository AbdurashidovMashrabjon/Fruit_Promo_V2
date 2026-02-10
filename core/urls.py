# core/urls.py - ADD THESE VOTING URLS TO YOUR EXISTING urls.py

from django.urls import path
from core.views import (
    # ... your existing views ...
    ConfigView,
    SessionStartView,
    SessionFinishView,
    LeaderboardView,
    PlayerProfileView,
    TournamentView,

    # NEW VOTING VIEWS
    VotingListView,
    VoteSubmitView,
    VotingResultsView,
    UserVotesView,
    FeaturedVotingView,
)

urlpatterns = [
    # Existing routes
    path('config/', ConfigView.as_view(), name='config'),
    path('session/start/', SessionStartView.as_view(), name='session-start'),
    path('session/finish/', SessionFinishView.as_view(), name='session-finish'),
    path('leaderboard/', LeaderboardView.as_view(), name='leaderboard'),
    path('profile/', PlayerProfileView.as_view(), name='profile'),
    path('tournaments/', TournamentView.as_view(), name='tournaments'),

    # NEW VOTING ROUTES
    path('votings/', VotingListView.as_view(), name='voting-list'),
    path('votings/featured/', FeaturedVotingView.as_view(), name='voting-featured'),
    path('votings/<int:category_id>/results/', VotingResultsView.as_view(), name='voting-results'),
    path('vote/submit/', VoteSubmitView.as_view(), name='vote-submit'),
    path('votes/history/', UserVotesView.as_view(), name='user-votes'),
]



