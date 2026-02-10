# core/models.py
from django.db import models
from django.core.validators import MinValueValidator
from django.utils.translation import gettext_lazy as _
from django.core.exceptions import ValidationError
from django.contrib.auth.models import AbstractBaseUser, BaseUserManager, PermissionsMixin
import uuid
import re
from django.core.validators import MinValueValidator, MaxValueValidator
from django.utils.translation import gettext_lazy as _
from django.utils import timezone


# =====================================================
# GameConfig
# =====================================================
class GameConfig(models.Model):
    """
    Singleton model for game configuration.
    Only one instance should exist.
    """
    config_version = models.PositiveIntegerField(default=1, editable=False)
    maintenance_mode = models.BooleanField(
        default=False,
        help_text=_("Enable to put the game in maintenance mode")
    )
    timer_seconds = models.PositiveIntegerField(
        default=60,
        help_text=_("Game duration in seconds"),
        validators=[MinValueValidator(10)]
    )
    promo_score_threshold = models.PositiveIntegerField(
        default=100,
        help_text=_("Score required to earn a promo code"),
        validators=[MinValueValidator(1)]
    )

    class Meta:
        verbose_name = _("Game Configuration")
        verbose_name_plural = _("Game Configuration")

    def save(self, *args, **kwargs):
        self.pk = 1
        if self.pk and GameConfig.objects.filter(pk=1).exists():
            self.config_version = GameConfig.objects.get(pk=1).config_version + 1
        super().save(*args, **kwargs)

    def __str__(self):
        return f"Config v{self.config_version}"

    @classmethod
    def load(cls):
        obj, created = cls.objects.get_or_create(pk=1)
        return obj

# =====================================================
# FruitCard
# =====================================================
class FruitCard(models.Model):
    title = models.CharField(max_length=100)
    image = models.ImageField(upload_to='fruits/', blank=True, null=True)
    code = models.CharField(max_length=50, unique=True)
    is_active = models.BooleanField(default=True)
    weight = models.PositiveIntegerField(default=1, validators=[MinValueValidator(1)])
    order = models.IntegerField(default=0)

    class Meta:
        ordering = ['order', 'title']
        indexes = [
            models.Index(fields=['is_active', 'weight']),
            models.Index(fields=['order']),
        ]

    def __str__(self):
        return self.title

# =====================================================
# TextCard
# =====================================================
class TextCard(models.Model):
    title = models.CharField(max_length=100)
    image = models.ImageField(upload_to='texts/', blank=True, null=True)
    correct_fruit = models.ForeignKey(
        FruitCard,
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name='text_cards'
    )
    code = models.CharField(max_length=50, unique=True)
    is_active = models.BooleanField(default=True)
    weight = models.PositiveIntegerField(default=1, validators=[MinValueValidator(1)])
    order = models.IntegerField(default=0)

    class Meta:
        ordering = ['order', 'title']
        indexes = [
            models.Index(fields=['is_active', 'weight']),
            models.Index(fields=['correct_fruit']),
            models.Index(fields=['order']),
        ]

    def __str__(self):
        return self.title

# =====================================================
# Player (Custom User Model)
# =====================================================
def uzbek_phone_validator(value):
    pattern = r'^\+998\d{9}$'
    if not re.match(pattern, value):
        raise ValidationError(_("Phone number must be in format +998XXXXXXXXX"))

class PlayerManager(BaseUserManager):
    def create_user(self, phone_number, name, password=None, **extra_fields):
        if not phone_number:
            raise ValueError('The Phone Number must be set')
        player = self.model(phone_number=phone_number, name=name, **extra_fields)
        if password:
            player.set_password(password)
        else:
            player.set_unusable_password()
        player.save(using=self._db)
        return player

    def create_superuser(self, phone_number, name, password=None, **extra_fields):
        extra_fields.setdefault('is_staff', True)
        extra_fields.setdefault('is_superuser', True)
        return self.create_user(phone_number, name, password, **extra_fields)

class Player(AbstractBaseUser, PermissionsMixin):
    THEME_CHOICES = [('light', _('Light')), ('dark', _('Dark'))]
    LANGUAGE_CHOICES = [('en', _('English')), ('uz', _('Uzbek')), ('ru', _('Russian'))]

    name = models.CharField(max_length=100, verbose_name=_("Name"))
    phone_number = models.CharField(
        max_length=13,
        unique=True,
        validators=[uzbek_phone_validator],
        db_index=True,
        verbose_name=_("Phone Number")
    )
    theme = models.CharField(max_length=20, default='dark', choices=THEME_CHOICES)
    language = models.CharField(max_length=10, default='en', choices=LANGUAGE_CHOICES)
    
    is_active = models.BooleanField(default=True)
    is_staff = models.BooleanField(default=False)
    
    created_at = models.DateTimeField(auto_now_add=True)

    objects = PlayerManager()

    USERNAME_FIELD = 'phone_number'
    REQUIRED_FIELDS = ['name']

    class Meta:
        verbose_name = _("Player")
        verbose_name_plural = _("Players")
        ordering = ['-created_at']

    def __str__(self):
        return f"{self.name} ({self.phone_number})"

    def get_total_sessions(self):
        return self.sessions.count()

    def get_best_score(self):
        best = self.sessions.order_by('-score_balls').first()
        return best.score_balls if best else 0

# =====================================================
# GameSession
# =====================================================
class GameSession(models.Model):
    # Removed Mode choices, defaults to Ranked behavior
    DIFFICULTY_CHOICES = [(1, _('Easy')), (2, _('Medium')), (3, _('Hard'))]
    ANTI_CHEAT_STATUS_CHOICES = [
        ('clean', _('Clean')), ('ok', _('OK')),
        ('suspicious', _('Suspicious')), ('flagged', _('Flagged')), ('rejected', _('Rejected')),
    ]

    session_id = models.CharField(max_length=100, unique=True, editable=False)
    player = models.ForeignKey(
        Player, on_delete=models.CASCADE, null=True, blank=True,
        related_name='sessions'
    )
    user_identifier = models.CharField(max_length=100, blank=True, null=True)
    # Mode is now always implied to be ranked/standard
    difficulty = models.IntegerField(choices=DIFFICULTY_CHOICES, default=1)
    score_balls = models.IntegerField(default=0, validators=[MinValueValidator(0)])
    started_at = models.DateTimeField(auto_now_add=True)
    ended_at = models.DateTimeField(null=True, blank=True)
    duration = models.IntegerField(default=0, validators=[MinValueValidator(0)])
    correct_count = models.IntegerField(default=0)
    wrong_count = models.IntegerField(default=0)
    best_combo = models.IntegerField(default=0)
    anti_cheat_status = models.CharField(
        max_length=50, choices=ANTI_CHEAT_STATUS_CHOICES, default='clean'
    )
    log_json = models.JSONField(default=dict, blank=True)

    class Meta:
        ordering = ['-started_at']
        indexes = [
            models.Index(fields=['-score_balls']),
            models.Index(fields=['-started_at']),
        ]

    def save(self, *args, **kwargs):
        if not self.session_id:
            self.session_id = str(uuid.uuid4())
        super().save(*args, **kwargs)

    def __str__(self):
        return f"Session {str(self.session_id)[:8]}... — {self.score_balls} pts"

# =====================================================
# Tournament
# =====================================================
class Tournament(models.Model):
    active = models.BooleanField(default=True)
    prize_pool = models.CharField(max_length=100, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    
    def __str__(self):
        return f"Tournament ({'Active' if self.active else 'Inactive'}) - {self.prize_pool}"


# core/models.py - ADD THESE VOTING MODELS TO YOUR EXISTING models.py

# =====================================================
# VotingCategory - Admin creates different voting topics
# =====================================================
class VotingCategory(models.Model):
    """
    Different voting categories that admins can create.
    Examples: "Game Difficulty Rating", "Favorite Fruit", "Feature Request"
    """
    CATEGORY_TYPE_CHOICES = [
        ('rating', _('Rating (1-5 stars)')),
        ('binary', _('Yes/No')),
        ('choice', _('Multiple Choice')),
        ('ranking', _('Ranking')),
    ]

    STATUS_CHOICES = [
        ('draft', _('Draft')),
        ('active', _('Active')),
        ('closed', _('Closed')),
        ('archived', _('Archived')),
    ]

    title = models.CharField(
        max_length=200,
        verbose_name=_("Voting Title"),
        help_text=_("E.g., 'Rate Game Difficulty', 'Favorite Season Theme'")
    )
    description = models.TextField(
        blank=True,
        verbose_name=_("Description"),
        help_text=_("Explain what this voting is about")
    )
    category_type = models.CharField(
        max_length=20,
        choices=CATEGORY_TYPE_CHOICES,
        default='rating',
        verbose_name=_("Voting Type")
    )
    status = models.CharField(
        max_length=20,
        choices=STATUS_CHOICES,
        default='draft',
        verbose_name=_("Status")
    )

    # Optional: Link to specific game elements
    related_fruit = models.ForeignKey(
        'FruitCard',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='votings',
        verbose_name=_("Related Fruit Card")
    )
    related_difficulty = models.IntegerField(
        choices=[(1, 'Easy'), (2, 'Medium'), (3, 'Hard'), (4, 'Ranked')],
        null=True,
        blank=True,
        verbose_name=_("Related Difficulty")
    )

    # Voting period
    start_date = models.DateTimeField(
        default=timezone.now,
        verbose_name=_("Start Date")
    )
    end_date = models.DateTimeField(
        null=True,
        blank=True,
        verbose_name=_("End Date"),
        help_text=_("Leave blank for no end date")
    )

    # Display settings
    show_in_profile = models.BooleanField(
        default=True,
        verbose_name=_("Show in Profile"),
        help_text=_("Display this voting in player profiles")
    )
    allow_multiple_votes = models.BooleanField(
        default=False,
        verbose_name=_("Allow Multiple Votes"),
        help_text=_("Can users vote more than once?")
    )
    require_authentication = models.BooleanField(
        default=True,
        verbose_name=_("Require Login"),
        help_text=_("Only authenticated users can vote")
    )

    # Ordering and visibility
    order = models.IntegerField(
        default=0,
        verbose_name=_("Display Order")
    )
    is_featured = models.BooleanField(
        default=False,
        verbose_name=_("Featured"),
        help_text=_("Highlight this voting")
    )

    # Metadata
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    created_by = models.ForeignKey(
        'Player',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='created_votings'
    )

    # Statistics (auto-calculated)
    total_votes = models.IntegerField(
        default=0,
        editable=False,
        verbose_name=_("Total Votes")
    )

    class Meta:
        ordering = ['order', '-created_at']
        verbose_name = _("Voting Category")
        verbose_name_plural = _("Voting Categories")
        indexes = [
            models.Index(fields=['status', 'show_in_profile']),
            models.Index(fields=['order']),
            models.Index(fields=['-created_at']),
        ]

    def __str__(self):
        return f"{self.title} ({self.get_status_display()})"

    def is_active(self):
        """Check if voting is currently active"""
        if self.status != 'active':
            return False
        now = timezone.now()
        if self.end_date and now > self.end_date:
            return False
        return now >= self.start_date

    def update_vote_count(self):
        """Update the total votes counter"""
        self.total_votes = self.votes.count()
        self.save(update_fields=['total_votes'])

    def get_results(self):
        """Get voting results summary"""
        from django.db.models import Count, Avg

        if self.category_type == 'rating':
            avg_rating = self.votes.aggregate(avg=Avg('rating_value'))['avg'] or 0
            rating_distribution = self.votes.values('rating_value').annotate(
                count=Count('id')
            ).order_by('rating_value')
            return {
                'average': round(avg_rating, 2),
                'distribution': list(rating_distribution),
                'total': self.total_votes
            }

        elif self.category_type == 'choice':
            choices = self.votes.values('choice_value').annotate(
                count=Count('id')
            ).order_by('-count')
            return {
                'choices': list(choices),
                'total': self.total_votes
            }

        elif self.category_type == 'binary':
            yes_count = self.votes.filter(binary_value=True).count()
            no_count = self.votes.filter(binary_value=False).count()
            return {
                'yes': yes_count,
                'no': no_count,
                'yes_percentage': round((yes_count / self.total_votes * 100), 1) if self.total_votes > 0 else 0,
                'total': self.total_votes
            }

        return {'total': self.total_votes}


# =====================================================
# VotingOption - Options for choice/ranking type votes
# =====================================================
class VotingOption(models.Model):
    """
    Options for multiple choice or ranking votes
    """
    category = models.ForeignKey(
        VotingCategory,
        on_delete=models.CASCADE,
        related_name='options',
        verbose_name=_("Voting Category")
    )
    text = models.CharField(
        max_length=200,
        verbose_name=_("Option Text")
    )
    description = models.TextField(
        blank=True,
        verbose_name=_("Description")
    )
    image = models.ImageField(
        upload_to='voting_options/',
        blank=True,
        null=True,
        verbose_name=_("Option Image")
    )
    order = models.IntegerField(
        default=0,
        verbose_name=_("Display Order")
    )
    is_active = models.BooleanField(
        default=True,
        verbose_name=_("Active")
    )

    # Vote count for this option
    vote_count = models.IntegerField(
        default=0,
        editable=False,
        verbose_name=_("Votes")
    )

    class Meta:
        ordering = ['category', 'order', 'text']
        verbose_name = _("Voting Option")
        verbose_name_plural = _("Voting Options")
        unique_together = [['category', 'text']]

    def __str__(self):
        return f"{self.category.title} - {self.text}"

    def update_vote_count(self):
        """Update vote count for this option"""
        self.vote_count = self.votes.count()
        self.save(update_fields=['vote_count'])


# =====================================================
# Vote - Individual votes from players
# =====================================================
class Vote(models.Model):
    """
    Individual vote from a player
    """
    category = models.ForeignKey(
        VotingCategory,
        on_delete=models.CASCADE,
        related_name='votes',
        verbose_name=_("Category")
    )
    player = models.ForeignKey(
        'Player',
        on_delete=models.CASCADE,
        related_name='votes',
        verbose_name=_("Player")
    )

    # Different vote value types based on category type
    rating_value = models.IntegerField(
        null=True,
        blank=True,
        validators=[MinValueValidator(1), MaxValueValidator(5)],
        verbose_name=_("Rating (1-5)")
    )
    binary_value = models.BooleanField(
        null=True,
        blank=True,
        verbose_name=_("Yes/No")
    )
    choice_value = models.ForeignKey(
        VotingOption,
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name='votes',
        verbose_name=_("Choice")
    )
    text_comment = models.TextField(
        blank=True,
        verbose_name=_("Comment"),
        help_text=_("Optional comment or feedback")
    )

    # Related game session (if vote is about a specific game)
    related_session = models.ForeignKey(
        'GameSession',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='votes',
        verbose_name=_("Related Game Session")
    )

    # Metadata
    voted_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    ip_address = models.GenericIPAddressField(
        null=True,
        blank=True,
        verbose_name=_("IP Address")
    )

    class Meta:
        ordering = ['-voted_at']
        verbose_name = _("Vote")
        verbose_name_plural = _("Votes")
        indexes = [
            models.Index(fields=['category', 'player']),
            models.Index(fields=['-voted_at']),
        ]
        # Prevent duplicate votes unless allowed
        # unique_together = [['category', 'player']]  # Commented - handled in clean()

    def __str__(self):
        return f"{self.player.name} - {self.category.title}"

    def clean(self):
        from django.core.exceptions import ValidationError

        # Check if multiple votes allowed
        if not self.category.allow_multiple_votes and not self.pk:
            existing = Vote.objects.filter(
                category=self.category,
                player=self.player
            ).exists()
            if existing:
                raise ValidationError(
                    _("You have already voted in this category.")
                )

        # Validate value based on category type
        if self.category.category_type == 'rating' and self.rating_value is None:
            raise ValidationError(_("Rating value is required"))

        if self.category.category_type == 'binary' and self.binary_value is None:
            raise ValidationError(_("Yes/No value is required"))

        if self.category.category_type == 'choice' and self.choice_value is None:
            raise ValidationError(_("Choice selection is required"))

    def save(self, *args, **kwargs):
        super().save(*args, **kwargs)

        # Update counters
        self.category.update_vote_count()
        if self.choice_value:
            self.choice_value.update_vote_count()


# =====================================================
# VotingResult - Cached results for performance
# =====================================================
class VotingResult(models.Model):
    """
    Pre-calculated voting results for performance
    Auto-updated when votes change
    """
    category = models.OneToOneField(
        VotingCategory,
        on_delete=models.CASCADE,
        related_name='result',
        verbose_name=_("Category")
    )

    # Results as JSON
    results_data = models.JSONField(
        default=dict,
        verbose_name=_("Results Data")
    )

    # Quick stats
    total_votes = models.IntegerField(default=0)
    average_rating = models.FloatField(null=True, blank=True)
    most_popular_choice = models.ForeignKey(
        VotingOption,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        verbose_name=_("Most Popular Choice")
    )

    last_updated = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = _("Voting Result")
        verbose_name_plural = _("Voting Results")

    def __str__(self):
        return f"Results: {self.category.title}"

    @classmethod
    def update_for_category(cls, category):
        """Update cached results for a category"""
        results = category.get_results()

        result, created = cls.objects.get_or_create(category=category)
        result.results_data = results
        result.total_votes = category.total_votes

        if category.category_type == 'rating':
            result.average_rating = results.get('average', 0)

        if category.category_type == 'choice' and results.get('choices'):
            top_choice_data = results['choices'][0]
            try:
                option = VotingOption.objects.get(
                    category=category,
                    text=top_choice_data['choice_value']
                )
                result.most_popular_choice = option
            except VotingOption.DoesNotExist:
                pass

        result.save()
        return result
