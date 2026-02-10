# core/admin.py
from django.contrib import admin
from django.db.models import Count, Max, Sum, Avg
from django.utils.html import format_html
from django.utils.safestring import mark_safe
from django.contrib import messages
from django.http import HttpResponse
from django.urls import reverse
from django.utils import timezone
import csv
import json
from .models import GameConfig, FruitCard, TextCard, Player, GameSession, Tournament


# core/admin.py - ADD THESE VOTING ADMINS TO YOUR EXISTING admin.py

from django.contrib import admin
from django.db.models import Count, Avg, Q
from django.utils.html import format_html
from django.utils.safestring import mark_safe
from django.contrib import messages
from django.http import HttpResponse
from django.urls import reverse, path
from django.shortcuts import render, redirect
from django.utils import timezone
from django.template.response import TemplateResponse
import csv
import json

# =====================================================
# Custom Filters
# =====================================================
class DifficultyFilter(admin.SimpleListFilter):
    title = 'Difficulty'
    parameter_name = 'difficulty'

    def lookups(self, request, model_admin):
        return (
            ('1', 'Easy'),
            ('2', 'Medium'),
            ('3', 'Hard'),
            ('4', 'Ranked'),
        )

    def queryset(self, request, queryset):
        if self.value():
            return queryset.filter(difficulty=self.value())
        return queryset


# =====================================================
# GameConfig - Singleton
# =====================================================
@admin.register(GameConfig)
class GameConfigAdmin(admin.ModelAdmin):
    list_display = ('config_version', 'maintenance_mode', 'timer_seconds', 'promo_score_threshold', 'status_badge')
    readonly_fields = ('config_version',)  # Removed 'updated_at' - field doesn't exist
    fieldsets = (
        ('General Settings', {
            'fields': ('maintenance_mode', 'timer_seconds', 'promo_score_threshold')
        }),
        ('Info', {
            'fields': ('config_version',),
            'description': '<p style="color:#666;font-style:italic">Version increments automatically on save.</p>'
        }),
    )

    def status_badge(self, obj):
        if obj.maintenance_mode:
            return mark_safe(
                '<span style="background:#dc3545;color:white;padding:6px 14px;border-radius:12px;font-weight:600;">'
                'MAINTENANCE</span>'
            )
        return mark_safe(
            '<span style="background:#28a745;color:white;padding:6px 14px;border-radius:12px;font-weight:600;">'
            'ACTIVE</span>'
        )
    status_badge.short_description = 'Status'

    def has_add_permission(self, request):
        return not GameConfig.objects.exists()

    def has_delete_permission(self, request, obj=None):
        return False

    def save_model(self, request, obj, form, change):
        if change:
            obj.config_version += 1
        super().save_model(request, obj, form, change)
        messages.success(request, 'Game configuration updated successfully!')


# =====================================================
# FruitCard
# =====================================================
@admin.register(FruitCard)
class FruitCardAdmin(admin.ModelAdmin):
    list_display = ('title', 'code', 'image_preview', 'is_active', 'weight', 'order', 'text_cards_count')
    list_filter = ('is_active', 'weight')
    search_fields = ('title', 'code')
    list_editable = ('is_active', 'weight', 'order')
    ordering = ('order', 'title')
    actions = ['activate_selected', 'deactivate_selected']

    def get_queryset(self, request):
        return super().get_queryset(request).annotate(text_cards_total=Count('text_cards'))

    def image_preview(self, obj):
        if obj.image:
            return format_html(
                '<img src="{}" style="width:60px;height:60px;object-fit:cover;border-radius:10px;border:2px solid #e2e8f0;" />',
                obj.image.url
            )
        return mark_safe('<span style="color:#aaa;font-style:italic">No image</span>')
    image_preview.short_description = 'Image'

    def text_cards_count(self, obj):
        count = getattr(obj, 'text_cards_total', 0)
        url = reverse('admin:core_textcard_changelist') + f'?correct_fruit__id__exact={obj.id}'
        if count == 0:
            return format_html('<a href="{}" style="color:#dc3545;font-weight:600">0</a>', url)
        return format_html('<a href="{}" style="color:#28a745;font-weight:600">{}</a>', url, count)
    text_cards_count.short_description = 'Text Cards'

    def activate_selected(self, request, queryset):
        updated = queryset.update(is_active=True)
        self.message_user(request, f'{updated} fruit card(s) activated.', messages.SUCCESS)
    activate_selected.short_description = 'Activate selected'

    def deactivate_selected(self, request, queryset):
        updated = queryset.update(is_active=False)
        self.message_user(request, f'{updated} fruit card(s) deactivated.', messages.WARNING)
    deactivate_selected.short_description = 'Deactivate selected'


# =====================================================
# TextCard
# =====================================================
@admin.register(TextCard)
class TextCardAdmin(admin.ModelAdmin):
    list_display = ('title', 'code', 'correct_fruit', 'image_preview', 'is_active', 'weight', 'order')
    list_filter = ('is_active', 'correct_fruit', 'weight')
    search_fields = ('title', 'code', 'correct_fruit__title')
    list_editable = ('is_active', 'weight', 'order')
    ordering = ('order', 'title')
    actions = ['activate_selected', 'deactivate_selected']
    raw_id_fields = ('correct_fruit',)

    def image_preview(self, obj):
        if obj.image:
            return format_html(
                '<img src="{}" style="width:60px;height:60px;object-fit:cover;border-radius:10px;border:2px solid #e2e8f0;" />',
                obj.image.url
            )
        return mark_safe('<span style="color:#aaa;font-style:italic">No image</span>')
    image_preview.short_description = 'Image'

    def activate_selected(self, request, queryset):
        updated = queryset.update(is_active=True)
        self.message_user(request, f'{updated} text card(s) activated.', messages.SUCCESS)

    def deactivate_selected(self, request, queryset):
        updated = queryset.update(is_active=False)
        self.message_user(request, f'{updated} text card(s) deactivated.', messages.WARNING)


# =====================================================
# Inlines
# =====================================================
class GameSessionInline(admin.TabularInline):
    model = GameSession
    fields = ('session_link', 'difficulty_badge', 'score_balls', 'duration_display', 'started_at')
    readonly_fields = fields
    ordering = ('-started_at',)
    extra = 0
    can_delete = False
    max_num = 20

    def session_link(self, obj):
        if obj.pk:
            url = reverse('admin:core_gamesession_change', args=[obj.pk])
            return format_html('<a href="{}" target="_blank"><code>{}</code></a>', url, str(obj.session_id)[:12] + '...')
        return '-'
    session_link.short_description = 'Session'

    def difficulty_badge(self, obj):
        colors = {1: '#28a745', 2: '#ffc107', 3: '#dc3545', 4: '#9c27b0'}
        labels = {1: 'Easy', 2: 'Medium', 3: 'Hard', 4: 'Ranked'}
        color = colors.get(obj.difficulty, '#6c757d')
        label = labels.get(obj.difficulty, 'Unknown')
        return mark_safe(f'<span style="background:{color};color:white;padding:4px 10px;border-radius:8px;font-size:11px;">{label}</span>')
    difficulty_badge.short_description = 'Mode'

    def duration_display(self, obj):
        if obj.duration:
            m, s = divmod(int(obj.duration), 60)
            return f"{m}m {s:02d}s"
        return '-'
    duration_display.short_description = 'Time'


# =====================================================
# Player Admin
# =====================================================
@admin.register(Player)
class PlayerAdmin(admin.ModelAdmin):
    list_display = ('name', 'phone_number', 'theme', 'language', 'total_sessions', 'best_score_display', 'total_playtime', 'last_login')
    list_filter = ('theme', 'language', 'created_at', 'last_login')
    search_fields = ('name', 'phone_number')
    readonly_fields = ('created_at', 'last_login', 'stats_summary')
    inlines = [GameSessionInline]
    date_hierarchy = 'created_at'
    actions = ['export_as_csv']

    def get_queryset(self, request):
        return super().get_queryset(request).annotate(
            total_sessions=Count('sessions'),
            best_score=Max('sessions__score_balls'),
            total_duration=Sum('sessions__duration')
        )

    def total_sessions(self, obj):
        return obj.total_sessions or 0
    total_sessions.short_description = 'Sessions'

    def best_score_display(self, obj):
        score = obj.best_score or 0
        if score > 0:
            return mark_safe(f'<strong style="color:#f59e0b;font-size:1.1em">🏆 {score}</strong>')
        return '—'
    best_score_display.short_description = 'Best Score'

    def total_playtime(self, obj):
        seconds = obj.total_duration or 0
        hours = seconds // 3600
        minutes = (seconds % 3600) // 60
        if hours > 0:
            return f"{hours}h {minutes}m"
        return f"{minutes}m"
    total_playtime.short_description = 'Playtime'

    def stats_summary(self, obj):
        sessions = obj.sessions.all()[:100]
        if not sessions:
            return mark_safe('<p><em>No games played yet.</em></p>')

        stats = sessions.aggregate(
            total=Count('id'),
            best=Max('score_balls'),
            avg=Avg('score_balls'),
            total_time=Sum('duration')
        )

        hours = int(stats['total_time'] or 0) // 3600
        mins = (int(stats['total_time'] or 0) % 3600) // 60

        html = f"""
        <div style="background:#f8f9fa;padding:18px;border-radius:12px;border-left:4px solid #007bff;">
            <h4 style="margin-top:0;color:#007bff">Player Statistics</h4>
            <ul style="margin:10px 0;padding-left:20px;">
                <li><strong>Sessions Played:</strong> {stats['total']}</li>
                <li><strong>Best Score:</strong> <span style="color:#f59e0b;font-weight:bold">🏆 {stats['best'] or 0}</span></li>
                <li><strong>Average Score:</strong> {round(stats['avg'] or 0, 1)}</li>
                <li><strong>Total Playtime:</strong> {hours}h {mins}m</li>
            </ul>
        </div>
        """
        return mark_safe(html)
    stats_summary.short_description = 'Summary'

    def export_as_csv(self, request, queryset):
        response = HttpResponse(content_type='text/csv')
        response['Content-Disposition'] = f'attachment; filename="players_{timezone.now().strftime("%Y%m%d")}.csv"'
        writer = csv.writer(response)
        writer.writerow(['Name', 'Phone', 'Theme', 'Language', 'Sessions', 'Best Score', 'Playtime (sec)', 'Created', 'Last Login'])
        for player in queryset:
            writer.writerow([
                player.name,
                player.phone_number,
                player.theme,
                player.language,
                player.total_sessions or 0,
                player.best_score or 0,
                player.total_duration or 0,
                player.created_at,
                player.last_login or '-'
            ])
        return response
    export_as_csv.short_description = 'Export Selected as CSV'


# =====================================================
# GameSession Admin
# =====================================================
@admin.register(GameSession)
class GameSessionAdmin(admin.ModelAdmin):
    list_display = ('session_short', 'player_link', 'difficulty_badge', 'score_display', 'duration_display', 'started_at', 'anti_cheat_status')
    list_filter = (DifficultyFilter, 'anti_cheat_status', 'started_at', 'ended_at')
    search_fields = ('session_id', 'player__name', 'player__phone_number')
    readonly_fields = ('session_id', 'player', 'started_at', 'ended_at', 'log_json_pretty')
    date_hierarchy = 'started_at'
    actions = ['export_as_csv']
    list_per_page = 50

    def session_short(self, obj):
        return format_html('<code style="font-size:11px">{}</code>', str(obj.session_id)[:16] + '...')
    session_short.short_description = 'Session ID'

    def player_link(self, obj):
        if obj.player:
            url = reverse('admin:core_player_change', args=[obj.player.pk])
            return format_html('<a href="{}"><strong>{}</strong><br><small>{}</small></a>', url, obj.player.name, obj.player.phone_number)
        return '-'
    player_link.short_description = 'Player'

    def difficulty_badge(self, obj):
        colors = {1: '#28a745', 2: '#ffc107', 3: '#dc3545', 4: '#9c27b0'}
        labels = {1: 'Easy', 2: 'Medium', 3: 'Hard', 4: 'Ranked'}
        color = colors.get(obj.difficulty, '#6c757d')
        label = labels.get(obj.difficulty, '?')
        return mark_safe(f'<span style="background:{color};color:white;padding:5px 12px;border-radius:10px;font-weight:600">{label}</span>')
    difficulty_badge.short_description = 'Mode'

    def score_display(self, obj):
        return format_html('<strong style="font-size:1.2em;color:#007bff">{}</strong>', obj.score_balls)
    score_display.short_description = 'Score'

    def duration_display(self, obj):
        if obj.duration:
            m, s = divmod(int(obj.duration), 60)
            return f"{m}:{s:02d}"
        return '-'
    duration_display.short_description = 'Time'

    def log_json_pretty(self, obj):
        if obj.log_json:
            try:
                pretty = json.dumps(obj.log_json, indent=2, ensure_ascii=False)
                return format_html(
                    '<pre style="background:#f8f9fa;padding:15px;border-radius:8px;font-size:12px;max-height:500px;overflow:auto;border:1px solid #ddd;">{}</pre>',
                    pretty
                )
            except:
                return 'Invalid JSON'
        return '-'
    log_json_pretty.short_description = 'Game Log (JSON)'

    def export_as_csv(self, request, queryset):
        response = HttpResponse(content_type='text/csv')
        response['Content-Disposition'] = f'attachment; filename="sessions_{timezone.now().strftime("%Y%m%d_%H%M")}.csv"'
        writer = csv.writer(response)
        writer.writerow(['Session ID', 'Player Name', 'Phone', 'Mode', 'Score', 'Duration (s)', 'Started At', 'Anti-Cheat'])
        for session in queryset.select_related('player'):
            writer.writerow([
                session.session_id,
                session.player.name if session.player else '-',
                session.player.phone_number if session.player else '-',
                session.get_difficulty_display(),
                session.score_balls,
                session.duration or 0,
                session.started_at,
                session.anti_cheat_status
            ])
        return response
    export_as_csv.short_description = 'Export Selected as CSV'

    def has_add_permission(self, request):
        return False


# =====================================================
# Tournament - Fixed to match your actual model
# =====================================================
@admin.register(Tournament)
class TournamentAdmin(admin.ModelAdmin):
    list_display = ('id', 'prize_pool', 'active', 'created_at')  # Only existing fields
    list_filter = ('active', 'created_at')
    search_fields = ('prize_pool',)
    readonly_fields = ('created_at',)
    ordering = ('-created_at',)

    fieldsets = (
        ('Tournament Details', {
            'fields': ('prize_pool', 'active')
        }),
        ('Metadata', {
            'fields': ('created_at',),
        }),
    )





# =====================================================
# Admin Site Branding
# =====================================================
admin.site.site_header = 'Fruit Match Game - Admin Panel'
admin.site.site_title = 'Fruit Game Admin'
admin.site.index_title = 'Welcome to Game Management Dashboard'

# Import your new voting models
from .models import VotingCategory, VotingOption, Vote, VotingResult


# =====================================================
# Voting Option Inline
# =====================================================
class VotingOptionInline(admin.TabularInline):
    model = VotingOption
    fields = ('text', 'description', 'image_preview', 'order', 'is_active', 'vote_count')
    readonly_fields = ('vote_count', 'image_preview')
    extra = 1
    ordering = ('order', 'text')

    def image_preview(self, obj):
        if obj.image:
            return format_html(
                '<img src="{}" style="width:50px;height:50px;object-fit:cover;border-radius:8px;" />',
                obj.image.url
            )
        return '-'

    image_preview.short_description = 'Preview'


# =====================================================
# Voting Category Admin
# =====================================================
@admin.register(VotingCategory)
class VotingCategoryAdmin(admin.ModelAdmin):
    list_display = (
        'title',
        'category_type_badge',
        'status_badge',
        'total_votes_display',
        'date_range',
        'show_in_profile',
        'is_featured',
        'created_at'
    )
    list_filter = (
        'status',
        'category_type',
        'show_in_profile',
        'is_featured',
        'require_authentication',
        'allow_multiple_votes',
        'created_at'
    )
    search_fields = ('title', 'description')
    readonly_fields = (
        'total_votes',
        'created_at',
        'updated_at',
        'results_summary',
        'quick_stats'
    )

    fieldsets = (
        ('Basic Information', {
            'fields': ('title', 'description', 'category_type', 'status')
        }),
        ('Voting Period', {
            'fields': ('start_date', 'end_date'),
            'description': 'Set when this voting will be active'
        }),
        ('Related Content (Optional)', {
            'fields': ('related_fruit', 'related_difficulty'),
            'classes': ('collapse',)
        }),
        ('Display Settings', {
            'fields': (
                'show_in_profile',
                'is_featured',
                'order',
                'allow_multiple_votes',
                'require_authentication'
            )
        }),
        ('Statistics', {
            'fields': ('total_votes', 'results_summary', 'quick_stats'),
            'classes': ('collapse',)
        }),
        ('Metadata', {
            'fields': ('created_by', 'created_at', 'updated_at'),
            'classes': ('collapse',)
        })
    )

    inlines = [VotingOptionInline]

    actions = [
        'activate_votings',
        'close_votings',
        'archive_votings',
        'export_results_csv',
        'recalculate_results'
    ]

    date_hierarchy = 'created_at'
    list_per_page = 25

    def get_queryset(self, request):
        qs = super().get_queryset(request)
        return qs.select_related('related_fruit', 'created_by').annotate(
            votes_count=Count('votes')
        )

    def category_type_badge(self, obj):
        colors = {
            'rating': '#3b82f6',  # Blue
            'binary': '#10b981',  # Green
            'choice': '#f59e0b',  # Amber
            'ranking': '#8b5cf6'  # Purple
        }
        icons = {
            'rating': 'fa-star',
            'binary': 'fa-check-circle',
            'choice': 'fa-list-ul',
            'ranking': 'fa-sort-amount-up'
        }
        color = colors.get(obj.category_type, '#6b7280')
        icon = icons.get(obj.category_type, 'fa-vote-yea')

        return mark_safe(
            f'<span style="background:{color};color:white;padding:6px 12px;'
            f'border-radius:10px;font-weight:600;font-size:11px;">'
            f'<i class="fas {icon}"></i> {obj.get_category_type_display()}</span>'
        )

    category_type_badge.short_description = 'Type'

    def status_badge(self, obj):
        colors = {
            'draft': '#6b7280',
            'active': '#10b981',
            'closed': '#f59e0b',
            'archived': '#ef4444'
        }
        color = colors.get(obj.status, '#6b7280')

        # Check if actually active
        is_live = obj.is_active()
        if obj.status == 'active' and not is_live:
            color = '#f59e0b'
            status_text = 'SCHEDULED'
        else:
            status_text = obj.get_status_display().upper()

        return mark_safe(
            f'<span style="background:{color};color:white;padding:6px 14px;'
            f'border-radius:12px;font-weight:700;font-size:10px;">{status_text}</span>'
        )

    status_badge.short_description = 'Status'

    def total_votes_display(self, obj):
        count = obj.total_votes
        if count == 0:
            return mark_safe('<span style="color:#9ca3af">0 votes</span>')

        # Link to votes list filtered by this category
        url = reverse('admin:core_vote_changelist') + f'?category__id__exact={obj.id}'
        return mark_safe(
            f'<a href="{url}" style="color:#3b82f6;font-weight:700;font-size:1.1em">'
            f'<i class="fas fa-poll"></i> {count:,}</a>'
        )

    total_votes_display.short_description = 'Total Votes'

    def date_range(self, obj):
        start = obj.start_date.strftime('%b %d, %Y')
        if obj.end_date:
            end = obj.end_date.strftime('%b %d, %Y')
            return f"{start} → {end}"
        return f"{start} → Ongoing"

    date_range.short_description = 'Period'

    def results_summary(self, obj):
        """Display voting results in admin"""
        if obj.total_votes == 0:
            return mark_safe('<p style="color:#9ca3af;font-style:italic">No votes yet</p>')

        results = obj.get_results()

        html = '<div style="background:#f8fafc;padding:20px;border-radius:12px;border:2px solid #e2e8f0;">'
        html += f'<h3 style="margin-top:0;color:#1e293b">📊 Results Summary</h3>'

        if obj.category_type == 'rating':
            avg = results.get('average', 0)
            stars = '⭐' * int(round(avg))
            html += f'<div style="font-size:1.8em;margin:15px 0">{stars} {avg:.2f}/5</div>'
            html += '<table style="width:100%;margin-top:15px">'
            html += '<tr><th>Rating</th><th>Count</th><th>Percentage</th></tr>'

            total = results['total']
            for item in results.get('distribution', []):
                rating = item['rating_value']
                count = item['count']
                pct = (count / total * 100) if total > 0 else 0
                bar_width = int(pct)

                html += f'<tr>'
                html += f'<td>{"⭐" * rating}</td>'
                html += f'<td><strong>{count}</strong></td>'
                html += f'<td>'
                html += f'<div style="background:#e2e8f0;border-radius:4px;overflow:hidden">'
                html += f'<div style="background:#3b82f6;color:white;padding:4px 8px;width:{bar_width}%">{pct:.1f}%</div>'
                html += f'</div></td>'
                html += f'</tr>'

            html += '</table>'

        elif obj.category_type == 'binary':
            yes_count = results.get('yes', 0)
            no_count = results.get('no', 0)
            yes_pct = results.get('yes_percentage', 0)

            html += '<div style="display:grid;grid-template-columns:1fr 1fr;gap:15px;margin-top:15px">'
            html += f'<div style="background:#10b981;color:white;padding:20px;border-radius:10px;text-align:center">'
            html += f'<div style="font-size:2em">✅</div>'
            html += f'<div style="font-size:2.5em;font-weight:bold">{yes_count}</div>'
            html += f'<div>Yes ({yes_pct:.1f}%)</div>'
            html += f'</div>'
            html += f'<div style="background:#ef4444;color:white;padding:20px;border-radius:10px;text-align:center">'
            html += f'<div style="font-size:2em">❌</div>'
            html += f'<div style="font-size:2.5em;font-weight:bold">{no_count}</div>'
            html += f'<div>No ({100 - yes_pct:.1f}%)</div>'
            html += f'</div>'
            html += '</div>'

        elif obj.category_type == 'choice':
            html += '<table style="width:100%;margin-top:15px">'
            html += '<tr><th>Choice</th><th>Votes</th><th>Percentage</th></tr>'

            total = results['total']
            for item in sorted(results.get('choices', []), key=lambda x: x['count'], reverse=True):
                choice = item.get('choice_value', 'N/A')
                count = item['count']
                pct = (count / total * 100) if total > 0 else 0
                bar_width = int(pct)

                html += f'<tr>'
                html += f'<td><strong>{choice}</strong></td>'
                html += f'<td>{count}</td>'
                html += f'<td>'
                html += f'<div style="background:#e2e8f0;border-radius:4px;overflow:hidden">'
                html += f'<div style="background:#8b5cf6;color:white;padding:4px 8px;width:{bar_width}%">{pct:.1f}%</div>'
                html += f'</div></td>'
                html += f'</tr>'

            html += '</table>'

        html += '</div>'
        return mark_safe(html)

    results_summary.short_description = 'Results'

    def quick_stats(self, obj):
        """Quick statistics widget"""
        votes = obj.votes.all()
        if not votes.exists():
            return mark_safe('<p style="color:#9ca3af">No data yet</p>')

        total = votes.count()
        with_comments = votes.exclude(text_comment='').count()
        unique_players = votes.values('player').distinct().count()

        # Votes per day
        if obj.start_date:
            days_active = max((timezone.now() - obj.start_date).days, 1)
            per_day = total / days_active
        else:
            per_day = 0

        html = '<div style="display:grid;grid-template-columns:repeat(2,1fr);gap:12px">'
        html += f'<div style="background:#eff6ff;padding:15px;border-radius:8px;border-left:4px solid #3b82f6">'
        html += f'<div style="font-size:2em;font-weight:bold;color:#1e40af">{unique_players}</div>'
        html += f'<div style="color:#64748b;font-size:0.9em">Unique Voters</div>'
        html += f'</div>'

        html += f'<div style="background:#fef3c7;padding:15px;border-radius:8px;border-left:4px solid #f59e0b">'
        html += f'<div style="font-size:2em;font-weight:bold;color:#b45309">{with_comments}</div>'
        html += f'<div style="color:#64748b;font-size:0.9em">With Comments</div>'
        html += f'</div>'

        html += f'<div style="background:#f0fdf4;padding:15px;border-radius:8px;border-left:4px solid #10b981">'
        html += f'<div style="font-size:2em;font-weight:bold;color:#047857">{per_day:.1f}</div>'
        html += f'<div style="color:#64748b;font-size:0.9em">Votes/Day</div>'
        html += f'</div>'

        html += f'<div style="background:#fdf2f8;padding:15px;border-radius:8px;border-left:4px solid #ec4899">'
        html += f'<div style="font-size:2em;font-weight:bold;color:#be185d">{total}</div>'
        html += f'<div style="color:#64748b;font-size:0.9em">Total Votes</div>'
        html += f'</div>'

        html += '</div>'
        return mark_safe(html)

    quick_stats.short_description = 'Quick Stats'

    # Actions
    def activate_votings(self, request, queryset):
        updated = queryset.update(status='active')
        self.message_user(
            request,
            f'{updated} voting(s) activated successfully!',
            messages.SUCCESS
        )

    activate_votings.short_description = '✅ Activate selected votings'

    def close_votings(self, request, queryset):
        updated = queryset.update(status='closed')
        self.message_user(
            request,
            f'{updated} voting(s) closed.',
            messages.WARNING
        )

    close_votings.short_description = '🔒 Close selected votings'

    def archive_votings(self, request, queryset):
        updated = queryset.update(status='archived')
        self.message_user(
            request,
            f'{updated} voting(s) archived.',
            messages.INFO
        )

    archive_votings.short_description = '📦 Archive selected votings'

    def export_results_csv(self, request, queryset):
        """Export voting results as CSV"""
        response = HttpResponse(content_type='text/csv')
        response[
            'Content-Disposition'] = f'attachment; filename="voting_results_{timezone.now().strftime("%Y%m%d")}.csv"'

        writer = csv.writer(response)
        writer.writerow(['Voting Title', 'Type', 'Status', 'Total Votes', 'Results Summary', 'Created'])

        for voting in queryset:
            results = voting.get_results()
            results_text = json.dumps(results)

            writer.writerow([
                voting.title,
                voting.get_category_type_display(),
                voting.get_status_display(),
                voting.total_votes,
                results_text,
                voting.created_at.strftime('%Y-%m-%d')
            ])

        return response

    export_results_csv.short_description = '📥 Export results as CSV'

    def recalculate_results(self, request, queryset):
        """Recalculate cached results"""
        count = 0
        for voting in queryset:
            VotingResult.update_for_category(voting)
            voting.update_vote_count()
            count += 1

        self.message_user(
            request,
            f'Recalculated results for {count} voting(s).',
            messages.SUCCESS
        )

    recalculate_results.short_description = '🔄 Recalculate results'

    def save_model(self, request, obj, form, change):
        if not change:  # New object
            obj.created_by = request.user
        super().save_model(request, obj, form, change)

        # Update results cache
        VotingResult.update_for_category(obj)


# =====================================================
# Voting Option Admin
# =====================================================
@admin.register(VotingOption)
class VotingOptionAdmin(admin.ModelAdmin):
    list_display = (
        'text',
        'category',
        'image_preview',
        'order',
        'is_active',
        'vote_count_display'
    )
    list_filter = ('category', 'is_active')
    search_fields = ('text', 'description', 'category__title')
    list_editable = ('order', 'is_active')
    readonly_fields = ('vote_count', 'image_preview_large')

    fieldsets = (
        (None, {
            'fields': ('category', 'text', 'description')
        }),
        ('Display', {
            'fields': ('image', 'image_preview_large', 'order', 'is_active')
        }),
        ('Statistics', {
            'fields': ('vote_count',)
        })
    )

    def image_preview(self, obj):
        if obj.image:
            return format_html(
                '<img src="{}" style="width:50px;height:50px;object-fit:cover;border-radius:8px;" />',
                obj.image.url
            )
        return '-'

    image_preview.short_description = 'Image'

    def image_preview_large(self, obj):
        if obj.image:
            return format_html(
                '<img src="{}" style="max-width:300px;max-height:300px;border-radius:12px;border:2px solid #e2e8f0;" />',
                obj.image.url
            )
        return mark_safe('<span style="color:#9ca3af">No image</span>')

    image_preview_large.short_description = 'Preview'

    def vote_count_display(self, obj):
        if obj.vote_count == 0:
            return mark_safe('<span style="color:#9ca3af">0</span>')

        url = reverse('admin:core_vote_changelist') + f'?choice_value__id__exact={obj.id}'
        return mark_safe(
            f'<a href="{url}" style="color:#10b981;font-weight:600">'
            f'<i class="fas fa-check-circle"></i> {obj.vote_count}</a>'
        )

    vote_count_display.short_description = 'Votes'


# =====================================================
# Vote Admin
# =====================================================
@admin.register(Vote)
class VoteAdmin(admin.ModelAdmin):
    list_display = (
        'id',
        'category_link',
        'player_link',
        'vote_value_display',
        'comment_preview',
        'voted_at',
        'session_link'
    )
    list_filter = (
        'category',
        'voted_at',
        ('choice_value', admin.RelatedOnlyFieldListFilter),
        'rating_value',
        'binary_value'
    )
    search_fields = (
        'player__name',
        'player__phone_number',
        'category__title',
        'text_comment'
    )
    readonly_fields = (
        'category',
        'player',
        'voted_at',
        'updated_at',
        'ip_address',
        'full_comment'
    )
    date_hierarchy = 'voted_at'
    list_per_page = 50

    fieldsets = (
        ('Vote Information', {
            'fields': ('category', 'player', 'related_session')
        }),
        ('Vote Value', {
            'fields': ('rating_value', 'binary_value', 'choice_value')
        }),
        ('Comment', {
            'fields': ('text_comment', 'full_comment')
        }),
        ('Metadata', {
            'fields': ('voted_at', 'updated_at', 'ip_address'),
            'classes': ('collapse',)
        })
    )

    actions = ['delete_selected_votes', 'export_votes_csv']

    def has_add_permission(self, request):
        return False  # Votes should come from frontend

    def category_link(self, obj):
        url = reverse('admin:core_votingcategory_change', args=[obj.category.pk])
        return format_html(
            '<a href="{}"><strong>{}</strong></a>',
            url,
            obj.category.title
        )

    category_link.short_description = 'Category'

    def player_link(self, obj):
        url = reverse('admin:core_player_change', args=[obj.player.pk])
        return format_html(
            '<a href="{}"><strong>{}</strong><br><small>{}</small></a>',
            url,
            obj.player.name,
            obj.player.phone_number
        )

    player_link.short_description = 'Player'

    def vote_value_display(self, obj):
        """Display the vote value based on category type"""
        if obj.category.category_type == 'rating' and obj.rating_value:
            stars = '⭐' * obj.rating_value
            return mark_safe(f'<span style="font-size:1.2em">{stars}</span>')

        elif obj.category.category_type == 'binary' and obj.binary_value is not None:
            if obj.binary_value:
                return mark_safe('<span style="color:#10b981;font-weight:bold;font-size:1.2em">✅ Yes</span>')
            else:
                return mark_safe('<span style="color:#ef4444;font-weight:bold;font-size:1.2em">❌ No</span>')

        elif obj.category.category_type == 'choice' and obj.choice_value:
            return mark_safe(
                f'<span style="background:#8b5cf6;color:white;padding:4px 10px;'
                f'border-radius:8px;font-size:11px;font-weight:600">{obj.choice_value.text}</span>'
            )

        return mark_safe('<span style="color:#9ca3af">—</span>')

    vote_value_display.short_description = 'Value'

    def comment_preview(self, obj):
        if obj.text_comment:
            preview = obj.text_comment[:50]
            if len(obj.text_comment) > 50:
                preview += '...'
            return mark_safe(f'<span style="color:#64748b;font-style:italic">"{preview}"</span>')
        return mark_safe('<span style="color:#cbd5e1">—</span>')

    comment_preview.short_description = 'Comment'

    def full_comment(self, obj):
        if obj.text_comment:
            return mark_safe(
                f'<div style="background:#f8fafc;padding:15px;border-radius:8px;'
                f'border-left:4px solid #3b82f6;max-width:600px">'
                f'<p style="margin:0;line-height:1.6">{obj.text_comment}</p></div>'
            )
        return mark_safe('<p style="color:#9ca3af">No comment</p>')

    full_comment.short_description = 'Full Comment'

    def session_link(self, obj):
        if obj.related_session:
            url = reverse('admin:core_gamesession_change', args=[obj.related_session.pk])
            return format_html(
                '<a href="{}" target="_blank"><code>{}</code></a>',
                url,
                str(obj.related_session.session_id)[:12] + '...'
            )
        return '-'

    session_link.short_description = 'Session'

    def delete_selected_votes(self, request, queryset):
        """Custom delete action with confirmation"""
        count = queryset.count()
        categories = set(queryset.values_list('category', flat=True))

        queryset.delete()

        # Update counters
        for cat_id in categories:
            try:
                category = VotingCategory.objects.get(pk=cat_id)
                category.update_vote_count()
                VotingResult.update_for_category(category)
            except VotingCategory.DoesNotExist:
                pass

        self.message_user(
            request,
            f'Deleted {count} vote(s) and updated counters.',
            messages.SUCCESS
        )

    delete_selected_votes.short_description = '🗑️ Delete selected votes'

    def export_votes_csv(self, request, queryset):
        """Export votes as CSV"""
        response = HttpResponse(content_type='text/csv')
        response['Content-Disposition'] = f'attachment; filename="votes_{timezone.now().strftime("%Y%m%d_%H%M")}.csv"'

        writer = csv.writer(response)
        writer.writerow([
            'ID', 'Category', 'Player Name', 'Phone', 'Vote Value',
            'Comment', 'Voted At', 'Session ID', 'IP Address'
        ])

        for vote in queryset.select_related('category', 'player', 'choice_value', 'related_session'):
            # Determine vote value
            if vote.rating_value:
                value = f'{vote.rating_value} stars'
            elif vote.binary_value is not None:
                value = 'Yes' if vote.binary_value else 'No'
            elif vote.choice_value:
                value = vote.choice_value.text
            else:
                value = '-'

            writer.writerow([
                vote.id,
                vote.category.title,
                vote.player.name,
                vote.player.phone_number,
                value,
                vote.text_comment or '-',
                vote.voted_at.strftime('%Y-%m-%d %H:%M:%S'),
                str(vote.related_session.session_id) if vote.related_session else '-',
                vote.ip_address or '-'
            ])

        return response

    export_votes_csv.short_description = '📥 Export as CSV'


# =====================================================
# Voting Result Admin (Read-only)
# =====================================================
@admin.register(VotingResult)
class VotingResultAdmin(admin.ModelAdmin):
    list_display = (
        'category',
        'total_votes',
        'average_rating_display',
        'popular_choice',
        'last_updated'
    )
    list_filter = ('last_updated',)
    search_fields = ('category__title',)
    readonly_fields = (
        'category',
        'results_data_pretty',
        'total_votes',
        'average_rating',
        'most_popular_choice',
        'last_updated'
    )

    fieldsets = (
        ('Category', {
            'fields': ('category',)
        }),
        ('Results', {
            'fields': ('total_votes', 'average_rating', 'most_popular_choice')
        }),
        ('Detailed Data', {
            'fields': ('results_data_pretty',)
        }),
        ('Metadata', {
            'fields': ('last_updated',)
        })
    )

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

    def average_rating_display(self, obj):
        if obj.average_rating:
            stars = '⭐' * int(round(obj.average_rating))
            return mark_safe(f'{stars} <strong>{obj.average_rating:.2f}</strong>')
        return '-'

    average_rating_display.short_description = 'Avg Rating'

    def popular_choice(self, obj):
        if obj.most_popular_choice:
            return obj.most_popular_choice.text
        return '-'

    popular_choice.short_description = 'Top Choice'

    def results_data_pretty(self, obj):
        if obj.results_data:
            try:
                pretty = json.dumps(obj.results_data, indent=2, ensure_ascii=False)
                return format_html(
                    '<pre style="background:#f8fafc;padding:15px;border-radius:8px;'
                    'max-height:400px;overflow:auto;border:1px solid #e2e8f0">{}</pre>',
                    pretty
                )
            except:
                return 'Invalid JSON'
        return '-'

    results_data_pretty.short_description = 'Results Data (JSON)'




