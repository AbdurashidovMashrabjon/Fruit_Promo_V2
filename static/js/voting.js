// static/js/voting.js - Voting System Frontend

const VotingSystem = {
    votings: [],
    userVotes: [],

    /**
     * Initialize voting system
     */
    async init() {
        console.log('[Voting] Initializing...');
        await this.loadVotings();
    },

    /**
     * Load all active votings from API
     */
    async loadVotings() {
        try {
            const response = await fetch('/api/votings/', {
                headers: {
                    'Content-Type': 'application/json',
                }
            });

            if (!response.ok) {
                throw new Error('Failed to load votings');
            }

            const data = await response.json();
            this.votings = data.votings || [];

            console.log(`[Voting] Loaded ${this.votings.length} votings`);
            return this.votings;
        } catch (error) {
            console.error('[Voting] Error loading votings:', error);
            return [];
        }
    },

    /**
     * Load user's voting history
     */
    async loadUserVotes() {
        try {
            const response = await fetch('/api/votes/history/', {
                headers: {
                    'Content-Type': 'application/json',
                }
            });

            if (!response.ok) {
                throw new Error('Failed to load user votes');
            }

            const data = await response.json();
            this.userVotes = data.votes || [];

            console.log(`[Voting] Loaded ${this.userVotes.length} user votes`);
            return this.userVotes;
        } catch (error) {
            console.error('[Voting] Error loading user votes:', error);
            return [];
        }
    },

    /**
     * Submit a vote
     */
    async submitVote(voteData) {
        try {
            const csrfToken = document.querySelector('[name=csrfmiddlewaretoken]').value;

            const response = await fetch('/api/vote/submit/', {
                method: 'POST',
                headers: {
                    'Content-Type': 'application/json',
                    'X-CSRFToken': csrfToken
                },
                body: JSON.stringify(voteData)
            });

            const data = await response.json();

            if (!response.ok) {
                throw new Error(data.error || 'Failed to submit vote');
            }

            console.log('[Voting] Vote submitted successfully');

            // Reload votings to update UI
            await this.loadVotings();

            return data;
        } catch (error) {
            console.error('[Voting] Error submitting vote:', error);
            throw error;
        }
    },

    /**
     * Get results for a voting category
     */
    async getResults(categoryId) {
        try {
            const response = await fetch(`/api/votings/${categoryId}/results/`);

            if (!response.ok) {
                throw new Error('Failed to load results');
            }

            const data = await response.json();
            return data;
        } catch (error) {
            console.error('[Voting] Error loading results:', error);
            return null;
        }
    },

    /**
     * Render voting cards in profile
     */
    renderVotings(containerId = 'voting-container') {
        const container = document.getElementById(containerId);
        if (!container) {
            console.warn('[Voting] Container not found:', containerId);
            return;
        }

        if (this.votings.length === 0) {
            container.innerHTML = `
                <div class="no-votings">
                    <i class="fas fa-poll" style="font-size: 3rem; color: #cbd5e1; margin-bottom: 15px;"></i>
                    <p style="color: #64748b;">No active votings at the moment</p>
                </div>
            `;
            return;
        }

        let html = '<div class="votings-grid">';

        this.votings.forEach(voting => {
            html += this.createVotingCard(voting);
        });

        html += '</div>';
        container.innerHTML = html;

        // Attach event listeners
        this.attachVotingListeners();
    },

    /**
     * Create HTML for a voting card
     */
    createVotingCard(voting) {
        const userVoted = voting.user_voted;
        const isFeatured = voting.is_featured;

        let card = `
            <div class="voting-card ${isFeatured ? 'featured' : ''}" data-voting-id="${voting.id}">
                ${isFeatured ? '<div class="featured-badge"><i class="fas fa-star"></i> Featured</div>' : ''}

                <div class="voting-header">
                    <h3>${voting.title}</h3>
                    ${voting.description ? `<p class="voting-description">${voting.description}</p>` : ''}
                    <div class="voting-stats">
                        <span><i class="fas fa-poll"></i> ${voting.total_votes} votes</span>
                    </div>
                </div>

                <div class="voting-body">
        `;

        if (userVoted) {
            // Show user's vote
            card += `
                <div class="vote-submitted">
                    <i class="fas fa-check-circle"></i>
                    <p>You've already voted!</p>
                    ${voting.allow_multiple_votes ? '<button class="btn-vote-again" onclick="VotingSystem.showVotingForm(' + voting.id + ')">Vote Again</button>' : ''}
                    <button class="btn-view-results" onclick="VotingSystem.showResults(' + voting.id + ')">
                        <i class="fas fa-chart-bar"></i> View Results
                    </button>
                </div>
            `;
        } else {
            // Show voting form
            card += this.createVotingForm(voting);
        }

        card += `
                </div>
            </div>
        `;

        return card;
    },

    /**
     * Create voting form based on type
     */
    createVotingForm(voting) {
        let form = `<form class="voting-form" data-voting-id="${voting.id}" data-type="${voting.category_type}">`;

        if (voting.category_type === 'rating') {
            form += `
                <div class="rating-input">
                    <div class="star-rating">
                        ${[1, 2, 3, 4, 5].map(i => `
                            <i class="fas fa-star star" data-rating="${i}"></i>
                        `).join('')}
                    </div>
                    <input type="hidden" name="rating_value" id="rating-${voting.id}" required>
                </div>
            `;
        } else if (voting.category_type === 'binary') {
            form += `
                <div class="binary-input">
                    <button type="button" class="btn-binary yes" data-value="true">
                        <i class="fas fa-thumbs-up"></i> Yes
                    </button>
                    <button type="button" class="btn-binary no" data-value="false">
                        <i class="fas fa-thumbs-down"></i> No
                    </button>
                    <input type="hidden" name="binary_value" required>
                </div>
            `;
        } else if (voting.category_type === 'choice') {
            form += `<div class="choice-input">`;
            voting.options.forEach(option => {
                form += `
                    <label class="choice-option">
                        <input type="radio" name="choice_value_id" value="${option.id}" required>
                        <div class="option-content">
                            ${option.image ? `<img src="${option.image}" alt="${option.text}">` : ''}
                            <span class="option-text">${option.text}</span>
                            ${option.description ? `<small>${option.description}</small>` : ''}
                        </div>
                    </label>
                `;
            });
            form += `</div>`;
        }

        // Comment field (optional)
        form += `
            <div class="comment-input">
                <textarea
                    name="text_comment"
                    placeholder="Add a comment (optional)..."
                    maxlength="500"
                    rows="3"
                ></textarea>
            </div>

            <button type="submit" class="btn-submit-vote">
                <i class="fas fa-paper-plane"></i> Submit Vote
            </button>
        `;

        form += `</form>`;
        return form;
    },

    /**
     * Attach event listeners to voting forms
     */
    attachVotingListeners() {
        // Star rating
        document.querySelectorAll('.star-rating .star').forEach(star => {
            star.addEventListener('click', (e) => {
                const rating = parseInt(e.target.dataset.rating);
                const container = e.target.closest('.rating-input');
                const input = container.querySelector('input[name="rating_value"]');
                input.value = rating;

                // Update visual stars
                container.querySelectorAll('.star').forEach((s, idx) => {
                    if (idx < rating) {
                        s.classList.add('selected');
                    } else {
                        s.classList.remove('selected');
                    }
                });
            });
        });

        // Binary buttons
        document.querySelectorAll('.btn-binary').forEach(btn => {
            btn.addEventListener('click', (e) => {
                const value = e.currentTarget.dataset.value;
                const container = e.currentTarget.closest('.binary-input');
                const input = container.querySelector('input[name="binary_value"]');
                input.value = value;

                // Update button states
                container.querySelectorAll('.btn-binary').forEach(b => b.classList.remove('selected'));
                e.currentTarget.classList.add('selected');
            });
        });

        // Form submissions
        document.querySelectorAll('.voting-form').forEach(form => {
            form.addEventListener('submit', async (e) => {
                e.preventDefault();
                await this.handleVoteSubmit(e.target);
            });
        });
    },

    /**
     * Handle vote form submission
     */
    async handleVoteSubmit(form) {
        const votingId = parseInt(form.dataset.votingId);
        const type = form.dataset.type;

        const voteData = {
            category_id: votingId,
            text_comment: form.querySelector('[name="text_comment"]')?.value || ''
        };

        // Get value based on type
        if (type === 'rating') {
            const ratingValue = parseInt(form.querySelector('[name="rating_value"]').value);
            if (!ratingValue) {
                alert('Please select a rating');
                return;
            }
            voteData.rating_value = ratingValue;
        } else if (type === 'binary') {
            const binaryValue = form.querySelector('[name="binary_value"]').value;
            if (binaryValue === '') {
                alert('Please select Yes or No');
                return;
            }
            voteData.binary_value = binaryValue === 'true';
        } else if (type === 'choice') {
            const choiceValue = form.querySelector('[name="choice_value_id"]:checked')?.value;
            if (!choiceValue) {
                alert('Please select an option');
                return;
            }
            voteData.choice_value_id = parseInt(choiceValue);
        }

        // Show loading
        const submitBtn = form.querySelector('.btn-submit-vote');
        const originalText = submitBtn.innerHTML;
        submitBtn.innerHTML = '<i class="fas fa-spinner fa-spin"></i> Submitting...';
        submitBtn.disabled = true;

        try {
            const result = await this.submitVote(voteData);

            // Show success message
            alert('✅ ' + result.message);

            // Reload votings to update UI
            await this.loadVotings();
            this.renderVotings();

            // Play success sound if available
            if (window.sounds && sounds.correct) {
                sounds.correct.play();
            }
        } catch (error) {
            alert('❌ ' + error.message);
            submitBtn.innerHTML = originalText;
            submitBtn.disabled = false;
        }
    },

    /**
     * Show results modal
     */
    async showResults(votingId) {
        const results = await this.getResults(votingId);
        if (!results) {
            alert('Failed to load results');
            return;
        }

        const voting = this.votings.find(v => v.id === votingId);
        if (!voting) return;

        let modalContent = `
            <div class="results-modal">
                <div class="results-header">
                    <h2>${voting.title}</h2>
                    <p>Total Votes: ${results.category.total_votes}</p>
                </div>
                <div class="results-body">
        `;

        if (voting.category_type === 'rating') {
            const avg = results.results.average || 0;
            modalContent += `
                <div class="rating-results">
                    <div class="average-rating">
                        <div class="stars">${'⭐'.repeat(Math.round(avg))}</div>
                        <div class="score">${avg.toFixed(2)} / 5.0</div>
                    </div>
                    <div class="rating-distribution">
            `;

            results.results.distribution.forEach(item => {
                const pct = (item.count / results.category.total_votes * 100).toFixed(1);
                modalContent += `
                    <div class="rating-bar">
                        <span class="rating-label">${'⭐'.repeat(item.rating_value)}</span>
                        <div class="bar-container">
                            <div class="bar-fill" style="width: ${pct}%"></div>
                        </div>
                        <span class="rating-count">${item.count} (${pct}%)</span>
                    </div>
                `;
            });

            modalContent += `</div></div>`;
        } else if (voting.category_type === 'binary') {
            const yesPct = results.results.yes_percentage || 0;
            const noPct = 100 - yesPct;

            modalContent += `
                <div class="binary-results">
                    <div class="result-bar yes" style="width: ${yesPct}%">
                        <span>✅ Yes: ${results.results.yes} (${yesPct.toFixed(1)}%)</span>
                    </div>
                    <div class="result-bar no" style="width: ${noPct}%">
                        <span>❌ No: ${results.results.no} (${noPct.toFixed(1)}%)</span>
                    </div>
                </div>
            `;
        } else if (voting.category_type === 'choice') {
            modalContent += `<div class="choice-results">`;

            results.results.choices.forEach(choice => {
                const pct = (choice.count / results.category.total_votes * 100).toFixed(1);
                modalContent += `
                    <div class="choice-result">
                        <span class="choice-name">${choice.choice_value}</span>
                        <div class="bar-container">
                            <div class="bar-fill" style="width: ${pct}%"></div>
                        </div>
                        <span class="choice-count">${choice.count} (${pct}%)</span>
                    </div>
                `;
            });

            modalContent += `</div>`;
        }

        modalContent += `
                </div>
                <button class="btn-close-modal" onclick="this.closest('.results-modal').remove()">
                    Close
                </button>
            </div>
        `;

        // Create and show modal
        const modal = document.createElement('div');
        modal.className = 'modal-overlay';
        modal.innerHTML = modalContent;
        document.body.appendChild(modal);
    },

    /**
     * Show voting form (for re-voting)
     */
    showVotingForm(votingId) {
        const voting = this.votings.find(v => v.id === votingId);
        if (!voting) return;

        // Find and update the card
        const card = document.querySelector(`[data-voting-id="${votingId}"]`);
        if (!card) return;

        const body = card.querySelector('.voting-body');
        body.innerHTML = this.createVotingForm(voting);

        this.attachVotingListeners();
    }
};

// Initialize on page load
document.addEventListener('DOMContentLoaded', () => {
    if (document.getElementById('voting-container')) {
        VotingSystem.init();
    }
});
