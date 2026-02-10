# core/views.py - FINAL PRODUCTION VERSION (December 2025)

from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status, permissions
from django.utils import timezone
from django.contrib.auth import login
from django.db import transaction
import traceback
from .models import (
    GameConfig, FruitCard, TextCard, GameSession,
    Player, Tournament
)
from .serializers import (
    GameConfigSerializer, FruitCardSerializer, TextCardSerializer,
    GameSessionStartSerializer, GameSessionFinishSerializer,
    LeaderboardEntrySerializer, PlayerSerializer,
    PlayerSettingsSerializer, TournamentSerializer
)

# core/views.py - ADD THESE VOTING VIEWS TO YOUR EXISTING views.py

from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status, permissions
from django.db.models import Count, Avg, Q
from django.core.exceptions import ValidationError
from django.utils import timezone

from .models import VotingCategory, VotingOption, Vote, VotingResult




# ====================== CONFIG ======================
class ConfigView(APIView):
    permission_classes = [permissions.AllowAny]

    def get(self, request):
        config = GameConfig.load()
        fruits = FruitCard.objects.filter(is_active=True)
        texts = TextCard.objects.filter(is_active=True)

        return Response({
            "config": GameConfigSerializer(config).data,
            "fruit_cards": FruitCardSerializer(fruits, many=True, context={'request': request}).data,
            "text_cards": TextCardSerializer(texts, many=True, context={'request': request}).data,
        })


# ====================== SESSION START ======================
class SessionStartView(APIView):
    permission_classes = [permissions.AllowAny]

    # Map frontend mode strings to integer difficulty values
    DIFFICULTY_MAP = {
        "easy": 1,
        "medium": 2,
        "hard": 3,
        "ranked": 4,
        "training": 4,  # fallback if needed
    }

    def post(self, request):
        serializer = GameSessionStartSerializer(data=request.data)
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

        phone = serializer.validated_data["phone_number"]
        name = serializer.validated_data["name"]
        mode = serializer.validated_data.get("mode", "ranked").lower()

        # Convert mode string to integer difficulty
        difficulty = self.DIFFICULTY_MAP.get(mode, 4)  # default to ranked = 4

        # Get or create player
        player, created = Player.objects.get_or_create(
            phone_number=phone,
            defaults={"name": name}
        )
        if not created and player.name != name:
            player.name = name

        player.last_login = timezone.now()
        player.save()

        # Log in the player
        login(request, player, backend='django.contrib.auth.backends.ModelBackend')

        # Create session with INTEGER difficulty
        session = GameSession.objects.create(
            player=player,
            difficulty=difficulty
        )

        return Response({
            "session_id": session.session_id,
            "server_time": timezone.now().isoformat(),
            "player": PlayerSerializer(player).data,
        }, status=status.HTTP_201_CREATED)


# ====================== SESSION FINISH ======================
class SessionFinishView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def post(self, request):
        serializer = GameSessionFinishSerializer(data=request.data)
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

        session_id = serializer.validated_data["session_id"]

        try:
            session = GameSession.objects.select_related('player').get(
                session_id=session_id,
                player=request.user  # Security: only own session
            )
        except GameSession.DoesNotExist:
            return Response({"error": "Session not found or not yours"}, status=status.HTTP_404_NOT_FOUND)

        if session.ended_at:
            return Response({"error": "Session already finished"}, status=status.HTTP_400_BAD_REQUEST)

        # Update session
        session.score_balls = serializer.validated_data["score_balls"]
        session.duration = serializer.validated_data["duration"]
        session.correct_count = serializer.validated_data.get("correct_count", 0)
        session.wrong_count = serializer.validated_data.get("wrong_count", 0)
        session.best_combo = serializer.validated_data.get("best_combo", 0)
        session.ended_at = timezone.now()
        session.save()

        new_promo_code = None
        config = GameConfig.load()

        if session.score_balls >= config.promo_score_threshold:
            from rewards.models import PromoCode

            try:
                with transaction.atomic():
                    promo = PromoCode.objects.select_for_update() \
                        .filter(is_used=False).first()

                    if promo:
                        promo.is_used = True
                        promo.player = session.player
                        promo.claimed_at = timezone.now()
                        promo.save()
                        new_promo_code = promo.code
            except Exception as e:
                print(f"[PROMO ERROR] {e}")
                traceback.print_exc()

        return Response({
            "status": "success",
            "new_promo_code": new_promo_code,
        })


# ====================== LEADERBOARD ======================
class LeaderboardView(APIView):
    permission_classes = [permissions.AllowAny]

    # Integer values for difficulty
    DIFFICULTY_MAP = {
        "easy": 1,
        "medium": 2,
        "hard": 3,
        "ranked": 4,
    }
    DEFAULT_DIFFICULTY = 4  # Ranked leaderboard by default

    def get(self, request):
        difficulty_param = request.query_params.get("difficulty")

        qs = GameSession.objects.filter(ended_at__isnull=False)

        if difficulty_param:
            try:
                if difficulty_param.isdigit():
                    difficulty = int(difficulty_param)
                else:
                    difficulty = self.DIFFICULTY_MAP.get(difficulty_param.lower())
                    if difficulty is None:
                        return Response(
                            {"error": "Invalid difficulty. Use: easy, medium, hard, ranked or number 1-4"},
                            status=status.HTTP_400_BAD_REQUEST
                        )
                qs = qs.filter(difficulty=difficulty)
            except ValueError:
                return Response({"error": "Invalid difficulty value"}, status=status.HTTP_400_BAD_REQUEST)
        else:
            qs = qs.filter(difficulty=self.DEFAULT_DIFFICULTY)  # Only ranked by default

        # Top 10: highest score, then fastest (lowest duration)
        top_10 = qs.order_by('-score_balls', 'duration')[:10]

        return Response(LeaderboardEntrySerializer(top_10, many=True).data)


# ====================== PLAYER PROFILE ======================
class PlayerProfileView(APIView):
    permission_classes = [permissions.AllowAny]

    def get(self, request):
        phone = request.query_params.get("phone_number")

        if phone:
            player, _ = Player.objects.get_or_create(
                phone_number=phone,
                defaults={"name": "Guest"}
            )
            player.last_login = timezone.now()
            player.save()
        elif request.user.is_authenticated:
            player = request.user
        else:
            return Response({"player": None, "history": [], "promos": []})

        history = GameSession.objects.filter(player=player) \
            .order_by('-started_at')[:20] \
            .values('started_at', 'score_balls', 'difficulty', 'duration')

        history_data = [
            {
                "date": h["started_at"],
                "score": h["score_balls"],
                "difficulty": h["difficulty"],
                "duration": h["duration"],
            }
            for h in history
        ]

        from rewards.models import PromoCode
        promos = PromoCode.objects.filter(player=player) \
            .order_by('-claimed_at') \
            .values('code', 'claimed_at')

        promo_data = [{"code": p['code'], "claimed_at": p['claimed_at']} for p in promos]

        return Response({
            "player": PlayerSerializer(player).data,
            "history": history_data,
            "promos": promo_data,
        })

    def patch(self, request):
        if not request.user.is_authenticated:
            return Response({"error": "Authentication required"}, status=status.HTTP_401_UNAUTHORIZED)

        serializer = PlayerSettingsSerializer(request.user, data=request.data, partial=True)
        if serializer.is_valid():
            serializer.save()
            return Response(serializer.data)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)


# ====================== TOURNAMENT ======================
class TournamentView(APIView):
    permission_classes = [permissions.AllowAny]

    def get(self, request):
        tournaments = Tournament.objects.filter(active=True)
        return Response(TournamentSerializer(tournaments, many=True).data)


# ====================== VOTING LIST ======================
class VotingListView(APIView):
    """
    GET: List all active votings for profile page
    """
    permission_classes = [permissions.AllowAny]

    def get(self, request):
        # Get all votings that should be shown in profile
        votings = VotingCategory.objects.filter(
            show_in_profile=True,
            status='active'
        ).prefetch_related('options').order_by('order', '-created_at')

        # Check if each voting is actually active
        active_votings = []
        for voting in votings:
            if voting.is_active():
                # Check if user has voted (if authenticated)
                user_voted = False
                user_vote = None

                if request.user.is_authenticated:
                    try:
                        user_vote = Vote.objects.get(
                            category=voting,
                            player=request.user
                        )
                        user_voted = True
                    except Vote.DoesNotExist:
                        pass

                # Get voting options for choice/ranking types
                options = []
                if voting.category_type in ['choice', 'ranking']:
                    options = [
                        {
                            'id': opt.id,
                            'text': opt.text,
                            'description': opt.description,
                            'image': request.build_absolute_uri(opt.image.url) if opt.image else None,
                            'vote_count': opt.vote_count
                        }
                        for opt in voting.options.filter(is_active=True).order_by('order')
                    ]

                # Build voting data
                voting_data = {
                    'id': voting.id,
                    'title': voting.title,
                    'description': voting.description,
                    'category_type': voting.category_type,
                    'total_votes': voting.total_votes,
                    'is_featured': voting.is_featured,
                    'allow_multiple_votes': voting.allow_multiple_votes,
                    'require_authentication': voting.require_authentication,
                    'user_voted': user_voted,
                    'options': options,
                    'end_date': voting.end_date.isoformat() if voting.end_date else None
                }

                # Include user's vote if they voted
                if user_voted and user_vote:
                    voting_data['user_vote'] = {
                        'rating_value': user_vote.rating_value,
                        'binary_value': user_vote.binary_value,
                        'choice_value': user_vote.choice_value.id if user_vote.choice_value else None,
                        'text_comment': user_vote.text_comment,
                        'voted_at': user_vote.voted_at.isoformat()
                    }

                active_votings.append(voting_data)

        return Response({
            'votings': active_votings,
            'total': len(active_votings)
        })


# ====================== SUBMIT VOTE ======================
class VoteSubmitView(APIView):
    """
    POST: Submit a vote
    """
    permission_classes = [permissions.AllowAny]

    def post(self, request):
        category_id = request.data.get('category_id')
        rating_value = request.data.get('rating_value')
        binary_value = request.data.get('binary_value')
        choice_value_id = request.data.get('choice_value_id')
        text_comment = request.data.get('text_comment', '')
        session_id = request.data.get('session_id')  # Optional

        # Validate category exists and is active
        try:
            category = VotingCategory.objects.get(id=category_id)
        except VotingCategory.DoesNotExist:
            return Response(
                {'error': 'Voting category not found'},
                status=status.HTTP_404_NOT_FOUND
            )

        # Check if voting is active
        if not category.is_active():
            return Response(
                {'error': 'This voting is not currently active'},
                status=status.HTTP_400_BAD_REQUEST
            )

        # Check authentication requirement
        if category.require_authentication and not request.user.is_authenticated:
            return Response(
                {'error': 'Authentication required to vote'},
                status=status.HTTP_401_UNAUTHORIZED
            )

        # Get player
        if request.user.is_authenticated:
            player = request.user
        else:
            # For non-authenticated votes, we need some identifier
            # You might want to use session or create anonymous votes
            return Response(
                {'error': 'Please log in to vote'},
                status=status.HTTP_401_UNAUTHORIZED
            )

        # Check if already voted (if multiple votes not allowed)
        if not category.allow_multiple_votes:
            existing_vote = Vote.objects.filter(
                category=category,
                player=player
            ).first()

            if existing_vote:
                return Response(
                    {'error': 'You have already voted in this category'},
                    status=status.HTTP_400_BAD_REQUEST
                )

        # Validate and create vote based on category type
        vote_data = {
            'category': category,
            'player': player,
            'text_comment': text_comment,
        }

        # Get IP address
        x_forwarded_for = request.META.get('HTTP_X_FORWARDED_FOR')
        if x_forwarded_for:
            ip = x_forwarded_for.split(',')[0]
        else:
            ip = request.META.get('REMOTE_ADDR')
        vote_data['ip_address'] = ip

        # Add session if provided
        if session_id:
            from .models import GameSession
            try:
                session = GameSession.objects.get(session_id=session_id, player=player)
                vote_data['related_session'] = session
            except GameSession.DoesNotExist:
                pass

        # Type-specific validation
        if category.category_type == 'rating':
            if rating_value is None or not (1 <= rating_value <= 5):
                return Response(
                    {'error': 'Rating must be between 1 and 5'},
                    status=status.HTTP_400_BAD_REQUEST
                )
            vote_data['rating_value'] = rating_value

        elif category.category_type == 'binary':
            if binary_value is None:
                return Response(
                    {'error': 'Please select Yes or No'},
                    status=status.HTTP_400_BAD_REQUEST
                )
            vote_data['binary_value'] = binary_value

        elif category.category_type == 'choice':
            if not choice_value_id:
                return Response(
                    {'error': 'Please select an option'},
                    status=status.HTTP_400_BAD_REQUEST
                )
            try:
                choice = VotingOption.objects.get(
                    id=choice_value_id,
                    category=category,
                    is_active=True
                )
                vote_data['choice_value'] = choice
            except VotingOption.DoesNotExist:
                return Response(
                    {'error': 'Invalid choice option'},
                    status=status.HTTP_400_BAD_REQUEST
                )

        # Create the vote
        try:
            vote = Vote.objects.create(**vote_data)

            # Update counters
            category.update_vote_count()
            if vote.choice_value:
                vote.choice_value.update_vote_count()

            # Update results cache
            VotingResult.update_for_category(category)

            return Response({
                'status': 'success',
                'message': 'Thank you for voting!',
                'vote_id': vote.id,
                'total_votes': category.total_votes
            }, status=status.HTTP_201_CREATED)

        except ValidationError as e:
            return Response(
                {'error': str(e)},
                status=status.HTTP_400_BAD_REQUEST
            )
        except Exception as e:
            return Response(
                {'error': 'Failed to submit vote'},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )


# ====================== VOTING RESULTS ======================
class VotingResultsView(APIView):
    """
    GET: Get results for a specific voting category
    """
    permission_classes = [permissions.AllowAny]

    def get(self, request, category_id):
        try:
            category = VotingCategory.objects.get(id=category_id)
        except VotingCategory.DoesNotExist:
            return Response(
                {'error': 'Voting category not found'},
                status=status.HTTP_404_NOT_FOUND
            )

        # Get or create cached results
        try:
            result = VotingResult.objects.get(category=category)
        except VotingResult.DoesNotExist:
            result = VotingResult.update_for_category(category)

        # Build response
        response_data = {
            'category': {
                'id': category.id,
                'title': category.title,
                'description': category.description,
                'category_type': category.category_type,
                'total_votes': category.total_votes
            },
            'results': result.results_data,
            'last_updated': result.last_updated.isoformat()
        }

        # Add specific result details based on type
        if category.category_type == 'rating' and result.average_rating:
            response_data['average_rating'] = result.average_rating

        if category.category_type == 'choice' and result.most_popular_choice:
            response_data['most_popular'] = {
                'id': result.most_popular_choice.id,
                'text': result.most_popular_choice.text,
                'votes': result.most_popular_choice.vote_count
            }

        return Response(response_data)


# ====================== USER'S VOTES HISTORY ======================
class UserVotesView(APIView):
    """
    GET: Get all votes by the current user
    """
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        votes = Vote.objects.filter(
            player=request.user
        ).select_related(
            'category',
            'choice_value',
            'related_session'
        ).order_by('-voted_at')

        votes_data = []
        for vote in votes:
            vote_info = {
                'id': vote.id,
                'category': {
                    'id': vote.category.id,
                    'title': vote.category.title,
                    'type': vote.category.category_type
                },
                'voted_at': vote.voted_at.isoformat(),
                'comment': vote.text_comment
            }

            # Add value based on type
            if vote.rating_value:
                vote_info['value'] = {
                    'type': 'rating',
                    'rating': vote.rating_value
                }
            elif vote.binary_value is not None:
                vote_info['value'] = {
                    'type': 'binary',
                    'answer': 'Yes' if vote.binary_value else 'No'
                }
            elif vote.choice_value:
                vote_info['value'] = {
                    'type': 'choice',
                    'choice': vote.choice_value.text
                }

            # Add session info if available
            if vote.related_session:
                vote_info['session'] = {
                    'id': str(vote.related_session.session_id),
                    'score': vote.related_session.score_balls,
                    'difficulty': vote.related_session.get_difficulty_display()
                }

            votes_data.append(vote_info)

        return Response({
            'votes': votes_data,
            'total': len(votes_data)
        })


# ====================== FEATURED VOTING ======================
class FeaturedVotingView(APIView):
    """
    GET: Get currently featured voting
    """
    permission_classes = [permissions.AllowAny]

    def get(self, request):
        featured = VotingCategory.objects.filter(
            status='active',
            is_featured=True,
            show_in_profile=True
        ).first()

        if not featured or not featured.is_active():
            return Response({
                'featured': None
            })

        # Get options if choice/ranking type
        options = []
        if featured.category_type in ['choice', 'ranking']:
            options = [
                {
                    'id': opt.id,
                    'text': opt.text,
                    'description': opt.description,
                    'image': request.build_absolute_uri(opt.image.url) if opt.image else None
                }
                for opt in featured.options.filter(is_active=True).order_by('order')
            ]

        # Check if user voted
        user_voted = False
        if request.user.is_authenticated:
            user_voted = Vote.objects.filter(
                category=featured,
                player=request.user
            ).exists()

        return Response({
            'featured': {
                'id': featured.id,
                'title': featured.title,
                'description': featured.description,
                'category_type': featured.category_type,
                'total_votes': featured.total_votes,
                'user_voted': user_voted,
                'options': options,
                'end_date': featured.end_date.isoformat() if featured.end_date else None
            }
        })

