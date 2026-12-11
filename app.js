/* ==========================================================
   CinéClub Student Association - Client Application Logic
   KinepoliCS: Auth, Admin, Movie Suggestions, Popcorn, History & Stats
   ========================================================== */

// Configuration de l'URL API :
// - En local (localhost / 127.0.0.1) : utilise le serveur local ("")
// - En production sur Render ou hébergement externe : utilise l'URL Render
const API_BASE_URL = (window.location.hostname === "localhost" || window.location.hostname === "127.0.0.1" || window.location.hostname === "0.0.0.0")
  ? ""
  : "https://kinepolics.onrender.com";

(function () {
  'use strict';

  // Helper: Escape HTML to prevent XSS
  function escapeHtml(str) {
    if (!str) return '';
    return String(str)
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;')
      .replace(/'/g, '&#039;');
  }

  // State
  const state = {
    token: localStorage.getItem('cinema_token') || '',
    user: JSON.parse(localStorage.getItem('cinema_user') || 'null'),
    username: localStorage.getItem('cinema_username') || '',
    cart: JSON.parse(localStorage.getItem('cinema_cart') || '[]'),
    myOrders: JSON.parse(localStorage.getItem('cinema_my_orders') || '[]'),
    activeGenre: 'all',
    movieSearch: '',
    movies: [],
    products: [],
    screenings: [],
    selectedTmdbMovie: null,
    searchDebounceTimer: null,
    selectedReviewRating: 5,
    treasuryOrders: [],
    treasuryRefills: [],
    editingTreasuryRefillId: null,
    adminMode: null,
    returnToVisitor: false,
    authMode: 'login', // 'login' or 'register'
    get isAdmin() {
      return !!(this.user && this.user.is_admin);
    }
  };

  // Helper: Fetch with API_BASE_URL and Authorization header if token exists
  async function authFetch(url, options = {}) {
    const fullUrl = url.startsWith('http') ? url : `${API_BASE_URL}${url}`;
    const headers = options.headers || {};
    if (state.token) {
      headers['Authorization'] = `Bearer ${state.token}`;
    }
    return fetch(fullUrl, { ...options, headers });
  }

  // DOM Elements
  const elements = {
    navLinks: document.querySelectorAll('.nav-link, .film-frame'),
    tabPanes: document.querySelectorAll('.tab-pane, .tab-content, section[id]'),

    // Auth
    loginBtn: document.getElementById('loginBtn'),
    logoutBtn: document.getElementById('logoutBtn'),
    visitorAdminAccess: document.getElementById('visitor-admin-access'),
    openAdminToolsBtn: document.getElementById('open-admin-tools-btn'),
    userDisplayName: document.getElementById('user-display-name') || document.querySelector('#loginBtn span'),
    authModal: document.getElementById('auth-modal'),
    closeAuthModalBtn: document.getElementById('close-auth-modal-btn'),
    authForm: document.getElementById('auth-form'),
    authModalTitle: document.getElementById('auth-modal-title'),
    tabLoginBtn: document.getElementById('tab-login-btn'),
    tabRegisterBtn: document.getElementById('tab-register-btn'),
    authUsernameInput: document.getElementById('auth-username-input'),
    authPasswordInput: document.getElementById('auth-password-input'),
    submitAuthBtn: document.getElementById('submit-auth-btn'),
    authErrorBanner: document.getElementById('auth-error-banner'),

    // Suggestions / Movies
    moviesGrid: document.getElementById('movies-grid') || document.querySelector('.movie-grid'),
    genreFilters: document.getElementById('genre-filters'),
    movieSearchInput: document.getElementById('movie-search-input'),

    // Snacks & Cart
    snacksGrid: document.getElementById('snacks-grid') || document.querySelector('.snack-grid'),
    openCartBtn: document.getElementById('open-cart-btn') || document.getElementById('cartBtn'),
    closeCartBtn: document.getElementById('close-cart-btn'),
    cartBackdrop: document.getElementById('cart-backdrop'),
    cartDrawer: document.getElementById('cart-drawer'),
    cartItemsList: document.getElementById('cart-items-list'),
    cartTotalDisplay: document.getElementById('cart-total-display'),
    headerCartCount: document.getElementById('cartCount') || document.getElementById('header-cart-count'),
    checkoutNameInput: document.getElementById('checkout-name-input'),
    placeOrderBtn: document.getElementById('place-order-btn'),
    cartBrowseBtn: document.getElementById('cart-browse-btn'),
    adminAddProductBtn: document.getElementById('admin-add-product-btn'),

    // Admin Product Modal
    adminProductModal: document.getElementById('admin-product-modal'),
    closeProductModalBtn: document.getElementById('close-product-modal-btn'),
    adminProductForm: document.getElementById('admin-product-form'),
    adminProductId: document.getElementById('admin-product-id'),
    adminProductName: document.getElementById('admin-product-name'),
    adminProductPrice: document.getElementById('admin-product-price'),
    adminProductFlavor: document.getElementById('admin-product-flavor'),
    adminNewFlavorInput: document.getElementById('admin-new-flavor-input'),
    adminAddFlavorBtn: document.getElementById('admin-add-flavor-btn'),
    adminFlavorChips: document.getElementById('admin-flavor-chips'),
    adminProductSize: document.getElementById('admin-product-size'),
    adminProductModalTitle: document.getElementById('admin-product-modal-title'),

    // Success Modal
    orderSuccessModal: document.getElementById('order-success-modal'),
    closeSuccessModalBtn: document.getElementById('close-success-modal-btn'),
    successOrderCode: document.getElementById('success-order-code'),
    successCustomerName: document.getElementById('success-customer-name'),
    successTotalPrice: document.getElementById('success-total-price'),
    successItemsList: document.getElementById('success-items-list'),

    // History Container & Review Modal
    historyList: document.getElementById('history-list'),
    reviewModal: document.getElementById('review-modal'),
    closeReviewModalBtn: document.getElementById('close-review-modal-btn'),
    reviewForm: document.getElementById('review-form'),
    reviewMovieId: document.getElementById('review-movie-id'),
    reviewMovieTitle: document.getElementById('review-movie-title'),
    starPicker: document.getElementById('star-picker'),
    starPickerLabel: document.getElementById('star-picker-label'),
    reviewRatingValue: document.getElementById('review-rating-value'),
    reviewTextInput: document.getElementById('review-text-input'),
    reviewWordInput: document.getElementById('review-word-input'),

    // Toast
    toastContainer: document.getElementById('toast-container'),

    // Suggestion Modal
    openSuggestModalBtn: document.getElementById('open-suggest-modal-btn'),
    suggestMovieModal: document.getElementById('suggest-movie-modal'),
    closeSuggestModalBtn: document.getElementById('close-suggest-modal-btn'),
    suggestMovieForm: document.getElementById('suggest-movie-form'),
    suggestTitleInput: document.getElementById('suggest-title-input'),
    suggestAuthorInput: document.getElementById('suggest-author-input'),

    // Statistics & Admin Users
    kpiScreenings: document.getElementById('kpi-screenings'),
    kpiUsers: document.getElementById('kpi-users'),
    kpiReviewers: document.getElementById('kpi-reviewers'),
    kpiRevenueCard: document.getElementById('kpi-revenue-card'),
    kpiRevenue: document.getElementById('kpi-revenue'),
    leaderboardReviewers: document.getElementById('leaderboard-reviewers'),
    leaderboardBuyers: document.getElementById('leaderboard-buyers'),
    leaderboardSuggesters: document.getElementById('leaderboard-suggesters'),
    adminUsersPanel: document.getElementById('admin-users-panel'),
    adminUsersList: document.getElementById('admin-users-list'),

    // stats et trucs utiles pour l'admin :
    adminSidebarStack: document.getElementById('admin-sidebar-stack'),
    adminTreasuryPanel: document.getElementById('admin-treasury-panel'),
    adminRefillToggle: document.getElementById('admin-refill-toggle'),
    adminRefillModal: document.getElementById('admin-refill-modal'),
    closeAdminRefillModalBtn: document.getElementById('close-admin-refill-modal-btn'),
    adminRefillModalTitle: document.getElementById('admin-refill-modal-title'),
    adminRefillSubmit: document.getElementById('admin-refill-submit'),
    adminTreasuryList: document.getElementById('admin-treasury-list'),
    adminRefillForm: document.getElementById('admin-refill-form'),
    adminRefillList: document.getElementById('admin-refill-list'),
    adminRefillDate: document.getElementById('admin-refill-date'),
    adminRefillDescription: document.getElementById('admin-refill-description'),
    adminRefillAmount: document.getElementById('admin-refill-amount'),
    adminModeBar: document.getElementById('admin-mode-bar'),
    adminModeHost: document.getElementById('admin-mode-host'),
    adminModeViewHost: document.getElementById('admin-mode-view-host'),
    exitAdminModeBtn: document.getElementById('exit-admin-mode-btn'),
    treasuryProfit: document.getElementById('treasury-profit'),
  };

  // ----------------- Initialization -----------------

  function resolveTabId(raw) {
    if (!raw) return null;
    const clean = raw.replace(/^#/, '');
    if (clean === 'vote' || clean === 'vote-section') return 'vote-section';
    if (clean === 'popcorn' || clean === 'popcorn-section') return 'popcorn-section';
    if (clean === 'history' || clean === 'history-section') return 'history-section';
    if (clean === 'stats' || clean === 'stats-section') return 'stats-section';
    return null;
  }

  async function init() {
    setupEventListeners();
    const initialTab =
      resolveTabId(window.location.hash) ||
      resolveTabId(localStorage.getItem('cinema_active_tab')) ||
      'vote-section';
    switchTab(initialTab);
    await checkCurrentUser();
    updateUserDisplay();
    updateCartUI();
    loadMovies();
    loadProducts();
    loadHistory();
    loadStats();
    loadAdminUsers();
  }

  // ----------------- Event Listeners -----------------

  function setupEventListeners() {
    document.querySelectorAll('[data-admin-mode]').forEach((button) => {
      button.addEventListener('click', () => enterAdminMode(button.dataset.adminMode));
    });

    if (elements.adminModeViewHost) {
      elements.adminModeViewHost.addEventListener('click', handleCurrentOrderActionClick);
    }

    document.querySelectorAll('[data-exit-admin-mode], #exit-admin-mode-btn').forEach((button) => {
      button.addEventListener('click', exitAdminMode);
    });

    if (elements.adminRefillToggle) {
      elements.adminRefillToggle.addEventListener('click', () => {
        openTreasuryRefillModal();
      });
    }

    if (elements.adminTreasuryList) {
      elements.adminTreasuryList.addEventListener('click', (event) => {
        const editButton = event.target.closest('.treasury-refill-edit');
        if (!editButton) return;
        const refill = state.treasuryRefills.find(
          (item) => String(item.id) === editButton.dataset.refillId
        );
        if (refill) openTreasuryRefillModal(refill);
      });
    }

    if (elements.closeAdminRefillModalBtn) {
      elements.closeAdminRefillModalBtn.addEventListener('click', closeAdminRefillModal);
    }

    if (elements.adminRefillModal) {
      elements.adminRefillModal.addEventListener('click', (event) => {
        if (event.target === elements.adminRefillModal) closeAdminRefillModal();
      });
    }

    // Navigation Tabs
    elements.navLinks.forEach((link) => {
      link.addEventListener('click', (e) => {
        e.preventDefault();
        if (state.adminMode) exitAdminMode(false);
        let tabId = link.dataset.tab;

        if (!tabId) {
          const href = link.getAttribute('href');
          if (href && href.startsWith('#')) {
            tabId = resolveTabId(href) || href.substring(1);
          }
        }

        if (tabId) switchTab(tabId);
      });
    });

    // Auth Button (Login when logged out, Logout confirmation when logged in)
    if (elements.loginBtn) {
      elements.loginBtn.addEventListener('click', () => {
        if (state.user && state.token) {
          if (confirm(`Voulez-vous vous déconnecter du compte « ${state.username} » ?`)) {
            handleLogout();
          }
        } else {
          openAuthModal('login');
        }
      });
    }

    // Logout Button
    if (elements.openAdminToolsBtn) {
      elements.openAdminToolsBtn.addEventListener('click', () => enterAdminMode('users'));
    }

    if (elements.logoutBtn) {
      elements.logoutBtn.addEventListener('click', () => {
        handleLogout();
      });
    }

    // Auth Modal Controls
    if (elements.closeAuthModalBtn) {
      elements.closeAuthModalBtn.addEventListener('click', closeAuthModal);
    }
    if (elements.authModal) {
      elements.authModal.addEventListener('click', (e) => {
        if (e.target === elements.authModal) closeAuthModal();
      });
    }
    if (elements.tabLoginBtn) {
      elements.tabLoginBtn.addEventListener('click', () => switchAuthTab('login'));
    }
    if (elements.tabRegisterBtn) {
      elements.tabRegisterBtn.addEventListener('click', () => switchAuthTab('register'));
    }
    if (elements.authForm) {
      elements.authForm.addEventListener('submit', handleAuthSubmit);
    }

    // Cart Drawer Controls
    if (elements.openCartBtn) elements.openCartBtn.addEventListener('click', openCart);
    if (elements.closeCartBtn) elements.closeCartBtn.addEventListener('click', closeCart);
    if (elements.cartBackdrop) elements.cartBackdrop.addEventListener('click', closeCart);
    if (elements.cartBrowseBtn) elements.cartBrowseBtn.addEventListener('click', closeCart);
    if (elements.placeOrderBtn) elements.placeOrderBtn.addEventListener('click', handlePlaceOrder);

    // Success Modal
    if (elements.closeSuccessModalBtn) {
      elements.closeSuccessModalBtn.addEventListener('click', () => {
        if (elements.orderSuccessModal) elements.orderSuccessModal.classList.add('hidden');
      });
    }

    if (elements.movieSearchInput) {
      elements.movieSearchInput.addEventListener('input', (event) => {
        state.movieSearch = event.target.value.trim().toLowerCase();
        renderMovies();
      });
    }

    // Genre Filter Buttons
    if (elements.genreFilters) {
      elements.genreFilters.querySelectorAll('.category-btn').forEach((btn) => {
        btn.addEventListener('click', () => {
          elements.genreFilters.querySelectorAll('.category-btn').forEach((b) => b.classList.remove('active'));
          btn.classList.add('active');
          state.activeGenre = btn.dataset.genre || 'all';
          renderMovies();
        });
      });
    }

    // Suggestion Modal — Open / Close
    if (elements.openSuggestModalBtn) {
      elements.openSuggestModalBtn.addEventListener('click', () => {
        if (elements.suggestMovieModal) elements.suggestMovieModal.classList.remove('hidden');
        if (state.username && elements.suggestAuthorInput && !elements.suggestAuthorInput.value) {
          elements.suggestAuthorInput.value = state.username;
        }
      });
    }

    if (elements.closeSuggestModalBtn) {
      elements.closeSuggestModalBtn.addEventListener('click', () => {
        if (elements.suggestMovieModal) elements.suggestMovieModal.classList.add('hidden');
      });
    }

    if (elements.suggestMovieModal) {
      elements.suggestMovieModal.addEventListener('click', (e) => {
        if (e.target === elements.suggestMovieModal) {
          elements.suggestMovieModal.classList.add('hidden');
        }
      });
    }

    // Suggestion Form — Submit
    if (elements.suggestMovieForm) {
      elements.suggestMovieForm.addEventListener('submit', handleSuggestMovieSubmit);
    }

    // TMDB Search Input in Suggestion Modal
    const suggestInput = document.getElementById('suggest-title-input');
    if (suggestInput) {
      suggestInput.addEventListener('input', (e) => {
        clearTimeout(state.searchDebounceTimer);
        const query = e.target.value.trim();

        resetSuggestPreview();

        if (query.length < 2) {
          hideSuggestDropdown();
          return;
        }

        state.searchDebounceTimer = setTimeout(() => {
          fetchTmdbCandidates(query);
        }, 300);
      });
    }

    // Close TMDB dropdown on outside click
    document.addEventListener('click', (e) => {
      const dropdown = document.getElementById('suggest-results-dropdown');
      const input = document.getElementById('suggest-title-input');
      if (dropdown && !dropdown.contains(e.target) && e.target !== input) {
        hideSuggestDropdown();
      }
    });

    // Admin Add Product Button
    if (elements.adminAddProductBtn) {
      elements.adminAddProductBtn.addEventListener('click', openAddProductModal);
    }

    if (elements.adminRefillForm) {
      elements.adminRefillForm.addEventListener('submit', handleTreasuryRefillSubmit);
    }
    if (elements.adminTreasuryList) {
      elements.adminTreasuryList.addEventListener('change', handleProjectionDateChange);
    }

    // Admin Product Modal Controls
    if (elements.closeProductModalBtn) {
      elements.closeProductModalBtn.addEventListener('click', closeProductModal);
    }
    if (elements.adminProductModal) {
      elements.adminProductModal.addEventListener('click', (e) => {
        if (e.target === elements.adminProductModal) closeProductModal();
      });
    }
    if (elements.adminProductForm) {
      elements.adminProductForm.addEventListener('submit', handleAdminProductSubmit);
    }
    if (elements.adminProductFlavor) {
      elements.adminProductFlavor.addEventListener('input', renderFlavorChips);
    }
    bindAddFlavorControl();

    // Review Modal Controls
    if (elements.closeReviewModalBtn) {
      elements.closeReviewModalBtn.addEventListener('click', closeReviewModal);
    }
    if (elements.reviewModal) {
      elements.reviewModal.addEventListener('click', (e) => {
        if (e.target === elements.reviewModal) closeReviewModal();
      });
    }
    if (elements.reviewForm) {
      elements.reviewForm.addEventListener('submit', handleReviewSubmit);
    }

    // Star Picker de 0 à 10 (par pas de 0.5 : ex. 7.5)
    if (elements.starPicker) {
      let starsHtml = '';
      for (let i = 1; i <= 10; i++) {
        const halfVal = i - 0.5;
        const fullVal = i;
        starsHtml += `
          <span class="star-item" data-index="${i}">
            ★
            <span class="star-half-zone left" data-rating="${halfVal}" title="${halfVal} / 10"></span>
            <span class="star-half-zone right" data-rating="${fullVal}" title="${fullVal} / 10"></span>
          </span>
        `;
      }
      elements.starPicker.innerHTML = starsHtml;

      elements.starPicker.querySelectorAll('.star-half-zone').forEach((zone) => {
        zone.addEventListener('click', (e) => {
          const rating = parseFloat(e.currentTarget.dataset.rating);
          setReviewRating(rating);
        });
      });
    }
  }

  // ----------------- Authentication Logic -----------------

  async function checkCurrentUser() {
    if (!state.token) return;
    try {
      const res = await authFetch('/api/auth/me');
      if (res.ok) {
        const data = await res.json();
        state.user = data.user;
        state.username = data.user.username;
        localStorage.setItem('cinema_user', JSON.stringify(data.user));
        localStorage.setItem('cinema_username', data.user.username);
      } else if (res.status === 401) {
        handleLogout(false);
      }
    } catch (err) {
      console.warn('Could not verify session with server:', err);
    }
  }

  function openAuthModal(mode = 'login') {
    switchAuthTab(mode);
    if (elements.authErrorBanner) elements.authErrorBanner.classList.add('hidden');
    if (elements.authModal) elements.authModal.classList.remove('hidden');
    if (elements.authUsernameInput) elements.authUsernameInput.focus();
  }

  function closeAuthModal() {
    if (elements.authModal) elements.authModal.classList.add('hidden');
  }

  function switchAuthTab(mode) {
    state.authMode = mode;
    if (elements.authErrorBanner) elements.authErrorBanner.classList.add('hidden');

    if (mode === 'login') {
      if (elements.tabLoginBtn) elements.tabLoginBtn.classList.add('active');
      if (elements.tabRegisterBtn) elements.tabRegisterBtn.classList.remove('active');
      if (elements.authModalTitle) elements.authModalTitle.textContent = 'Connexion Spectateur';
      if (elements.submitAuthBtn) elements.submitAuthBtn.textContent = 'Se connecter';
    } else {
      if (elements.tabRegisterBtn) elements.tabRegisterBtn.classList.add('active');
      if (elements.tabLoginBtn) elements.tabLoginBtn.classList.remove('active');
      if (elements.authModalTitle) elements.authModalTitle.textContent = 'Créer un Compte';
      if (elements.submitAuthBtn) elements.submitAuthBtn.textContent = "S'inscrire";
    }
  }

  async function handleAuthSubmit(e) {
    e.preventDefault();
    const username = elements.authUsernameInput ? elements.authUsernameInput.value.trim() : '';
    const password = elements.authPasswordInput ? elements.authPasswordInput.value : '';

    if (!username || !password) {
      showAuthError('Veuillez renseigner un pseudo et un mot de passe.');
      return;
    }

    const endpoint = state.authMode === 'login' ? '/api/auth/login' : '/api/auth/register';

    try {
      const res = await authFetch(endpoint, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ username, password }),
      });

      const data = await res.json();

      if (!res.ok) {
        showAuthError(data.error || "Erreur lors de l'authentification.");
        return;
      }

      state.token = data.token;
      state.user = data.user;
      state.username = data.user.username;

      localStorage.setItem('cinema_token', data.token);
      localStorage.setItem('cinema_user', JSON.stringify(data.user));
      localStorage.setItem('cinema_username', data.user.username);

      closeAuthModal();
      updateUserDisplay();
      showToast(data.message || `Bienvenue ${state.username} !`, 'success');

      renderMovies();
      renderProducts();
      loadHistory();
      loadStats();
      loadAdminUsers();
    } catch (err) {
      console.error(err);
      showAuthError('Erreur de connexion au serveur.');
    }
  }

  function showAuthError(msg) {
    if (!elements.authErrorBanner) return;
    elements.authErrorBanner.textContent = msg;
    elements.authErrorBanner.classList.remove('hidden');
  }

  function handleLogout(showNotification = true) {
    state.token = '';
    state.user = null;
    state.username = '';

    localStorage.removeItem('cinema_token');
    localStorage.removeItem('cinema_user');
    localStorage.removeItem('cinema_username');

    updateUserDisplay();
    renderMovies();
    renderProducts();
    loadStats();
    loadAdminUsers();

    if (showNotification) {
      showToast('Déconnexion réussie. À bientôt !', 'info');
    }
  }

  function updateUserDisplay() {
    if (elements.visitorAdminAccess) {
      elements.visitorAdminAccess.classList.toggle('hidden', !state.isAdmin);
    }

    if (state.user) {
      const adminBadge = state.isAdmin ? ' (Admin)' : '';
      const text = `${state.username}${adminBadge}`;
      if (elements.userDisplayName) elements.userDisplayName.textContent = text;
      if (elements.loginBtn) elements.loginBtn.title = 'Cliquer pour se déconnecter';
      if (elements.logoutBtn) elements.logoutBtn.classList.remove('hidden');
      if (elements.checkoutNameInput) {
        elements.checkoutNameInput.value = state.username;
        elements.checkoutNameInput.placeholder = '';
      }
    } else {
      if (elements.userDisplayName) elements.userDisplayName.textContent = 'Se connecter';
      if (elements.loginBtn) elements.loginBtn.title = 'Se connecter ou créer un compte';
      if (elements.logoutBtn) elements.logoutBtn.classList.add('hidden');
      if (elements.checkoutNameInput) {
        elements.checkoutNameInput.value = '';
        elements.checkoutNameInput.placeholder = 'Connectez-vous pour passer commande';
      }
    }

    renderProducts();
  }

  // ----------------- TMDB Search Integration -----------------

  async function fetchTmdbCandidates(query) {
    const dropdown = document.getElementById('suggest-results-dropdown');
    if (!dropdown) return;

    try {
      const res = await authFetch(`/api/tmdb/search?query=${encodeURIComponent(query)}`);
      const data = await res.json();
      const results = data.results || [];

      if (results.length === 0) {
        dropdown.innerHTML = `<div class="suggest-no-results">Aucun film trouvé sur TMDB</div>`;
        dropdown.classList.remove('hidden');
        return;
      }

      dropdown.innerHTML = results
        .map(
          (m) => `
        <div class="suggest-result-item" data-tmdb-id="${m.id}">
          <img src="${escapeHtml(m.poster_url || 'visuals/logo_kinepolics_rounded.png')}" alt="${escapeHtml(m.poster_url ? m.title : 'Affiche indisponible')}" class="suggest-result-poster${m.poster_url ? '' : ' poster-placeholder'}" />
          <div class="suggest-result-text">
            <strong>${escapeHtml(m.title)}</strong>
            <span>${m.year || ''}</span>
          </div>
        </div>
      `
        )
        .join('');

      dropdown.classList.remove('hidden');

      dropdown.querySelectorAll('.suggest-result-poster:not(.poster-placeholder)').forEach((poster) => {
        poster.addEventListener('error', () => {
          poster.src = 'visuals/logo_kinepolics_rounded.png';
          poster.classList.add('poster-placeholder');
        }, { once: true });
      });

      dropdown.querySelectorAll('.suggest-result-item').forEach((item, index) => {
        item.addEventListener('click', () => {
          selectTmdbCandidate(results[index]);
        });
      });
    } catch (err) {
      console.error('Erreur recherche TMDB', err);
    }
  }

  function selectTmdbCandidate(movie) {
    state.selectedTmdbMovie = movie;
    hideSuggestDropdown();

    const titleInput = document.getElementById('suggest-title-input');
    const previewContainer = document.getElementById('suggest-preview-container');
    const previewPoster = document.getElementById('suggest-preview-poster');
    const previewTitle = document.getElementById('suggest-preview-title');
    const previewYear = document.getElementById('suggest-preview-year');
    const previewSynopsis = document.getElementById('suggest-preview-synopsis');
    const submitBtn = document.getElementById('submit-suggest-btn');

    if (titleInput) titleInput.value = movie.title;
    if (previewPoster) {
      previewPoster.src = movie.poster_url || 'visuals/logo_kinepolics_rounded.png';
      previewPoster.classList.toggle('poster-placeholder', !movie.poster_url);
      previewPoster.onerror = () => {
        previewPoster.onerror = null;
        previewPoster.src = 'visuals/logo_kinepolics_rounded.png';
        previewPoster.classList.add('poster-placeholder');
      };
    }
    if (previewTitle) previewTitle.textContent = movie.title;
    if (previewYear) previewYear.textContent = movie.year ? `(${movie.year})` : '';
    if (previewSynopsis) previewSynopsis.textContent = movie.synopsis;

    if (previewContainer) previewContainer.classList.remove('hidden');

    if (submitBtn) {
      submitBtn.disabled = false;
      submitBtn.style.opacity = '1';
      submitBtn.style.cursor = 'pointer';
    }
  }

  function resetSuggestPreview() {
    state.selectedTmdbMovie = null;
    const previewContainer = document.getElementById('suggest-preview-container');
    const submitBtn = document.getElementById('submit-suggest-btn');

    if (previewContainer) previewContainer.classList.add('hidden');
    if (submitBtn) {
      submitBtn.disabled = true;
      submitBtn.style.opacity = '0.5';
      submitBtn.style.cursor = 'not-allowed';
    }
  }

  function hideSuggestDropdown() {
    const dropdown = document.getElementById('suggest-results-dropdown');
    if (dropdown) dropdown.classList.add('hidden');
  }

  function inferMovieGenre(tmdbMovie) {
    const genreNames = (tmdbMovie.genre_ids || []).map((genreId) => ({
      28: 'Action', 12: 'Fantasy & Sci-Fi', 16: 'Animation', 35: 'Comédie',
      80: 'Action', 18: 'Drames', 14: 'Fantasy & Sci-Fi', 27: 'Horreur',
      10402: 'Comédie musicale', 10749: 'Romance', 878: 'Fantasy & Sci-Fi',
      53: 'Horreur', 10752: 'Action'
    }[genreId])).filter(Boolean);

    if (genreNames.includes('Horreur')) return 'Horreur';
    if (genreNames.includes('Animation')) return 'Animation';
    if (genreNames.includes('Fantasy & Sci-Fi')) return 'Fantasy & Sci-Fi';
    if (genreNames.includes('Romance')) return 'Romance';
    if (genreNames.includes('Comédie musicale')) return 'Comédie musicale';
    if (genreNames.includes('Drames')) return 'Drames';
    if (genreNames.includes('Comédie')) return 'Comédie';
    if (genreNames.includes('Action')) return 'Action';
    return 'Films cultes';
  }

  async function handleSuggestMovieSubmit(e) {
    e.preventDefault();

    if (!state.selectedTmdbMovie) {
      showToast('Veuillez sélectionner un film dans la liste TMDB.', 'error');
      return;
    }

    const authorInput = document.getElementById('suggest-author-input');
    const modal = document.getElementById('suggest-movie-modal');

    const author = (authorInput ? authorInput.value.trim() : '') || state.username || 'Anonyme';

    const payload = {
      title: state.selectedTmdbMovie.title,
      year: state.selectedTmdbMovie.year,
      synopsis: state.selectedTmdbMovie.synopsis,
      poster_url: state.selectedTmdbMovie.poster_url,
      genre: inferMovieGenre(state.selectedTmdbMovie),
      suggested_by: author,
    };

    try {
      const res = await authFetch('/api/movies/suggest', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
      });

      const data = await res.json();
      if (!res.ok && !data.already_exists) {
        showToast(data.error || 'Erreur lors de la suggestion.', 'error');
        return;
      }

      if (data.already_exists) {
        showToast(data.message || 'Ce film a déjà été proposé !', 'info');
      } else {
        showToast(data.message || 'Film ajouté aux suggestions !', 'success');
      }

      resetSuggestPreview();
      if (document.getElementById('suggest-title-input')) {
        document.getElementById('suggest-title-input').value = '';
      }
      if (modal) modal.classList.add('hidden');

      loadMovies();
    } catch (err) {
      console.error(err);
      showToast('Erreur de connexion.', 'error');
    }
  }

  // ----------------- Toast Notifications -----------------

  function showToast(message, type = 'info') {
    if (!elements.toastContainer) return;

    const toast = document.createElement('div');
    toast.className = `toast ${type}`;

    toast.innerHTML = `<span>${escapeHtml(message)}</span>`;
    elements.toastContainer.appendChild(toast);

    setTimeout(() => {
      toast.style.opacity = '0';
      toast.style.transform = 'translateX(100%)';
      toast.style.transition = 'all 0.3s ease';
      setTimeout(() => toast.remove(), 300);
    }, 3500);
  }

  // ----------------- Navigation -----------------

  async function enterAdminMode(mode) {
    if (!state.token) return;
    if (mode !== 'orders' && !state.isAdmin) return;

    state.adminMode = mode;
    state.returnToVisitor = false;
    document.body.classList.add('admin-mode-active');
    const visitorHeader = document.querySelector('.hero-poster');
    visitorHeader?.classList.add('hidden');
    elements.adminModeBar?.querySelectorAll('[data-admin-mode]').forEach((button) => {
      button.classList.toggle('active', button.dataset.adminMode === mode);
    });

    elements.tabPanes.forEach((pane) => {
      pane.style.display = 'none';
      pane.classList.remove('active');
    });

    if (elements.adminModeHost) elements.adminModeHost.classList.remove('hidden');
    if (elements.adminModeViewHost) elements.adminModeViewHost.innerHTML = '';

    if (mode === 'users' && elements.adminUsersPanel) {
      elements.adminModeViewHost?.appendChild(elements.adminUsersPanel);
    } else if (mode === 'treasury' && elements.adminTreasuryPanel) {
      elements.adminModeViewHost?.appendChild(elements.adminTreasuryPanel);
    } else if (mode === 'orders') {
      if (!state.treasuryOrders.length) {
        if (state.isAdmin) {
          await loadAdminTreasury();
        } else {
          try {
            const res = await authFetch('/api/orders');
            const data = await res.json();
            if (res.ok) state.treasuryOrders = data.orders || [];
          } catch (err) {
            console.error('Erreur chargement commandes', err);
          }
        }
      }
      renderCurrentOrders();
    }
  }

  function exitAdminMode(restoreTab = true) {
    state.adminMode = null;
    state.returnToVisitor = true;
    document.body.classList.remove('admin-mode-active');
    document.querySelector('.hero-poster')?.classList.remove('hidden');
    elements.adminModeHost?.classList.add('hidden');

    if (elements.adminUsersPanel && elements.adminSidebarStack) {
      elements.adminSidebarStack.appendChild(elements.adminUsersPanel);
    }
    if (elements.adminTreasuryPanel && elements.adminSidebarStack) {
      elements.adminSidebarStack.appendChild(elements.adminTreasuryPanel);
    }

    elements.adminModeViewHost && (elements.adminModeViewHost.innerHTML = '');
    elements.adminModeBar?.querySelectorAll('[data-admin-mode]').forEach((button) => button.classList.remove('active'));

    if (restoreTab) {
      const activeTab = resolveTabId(localStorage.getItem('cinema_active_tab')) || 'vote-section';
      switchTab(activeTab);
    }
  }

  function switchTab(tabId) {
    elements.navLinks.forEach((link) => {
      const linkTab = link.dataset.tab || (link.getAttribute('href') ? link.getAttribute('href').replace('#', '') : '');
      const isMatch =
        linkTab === tabId ||
        linkTab === tabId.replace('-section', '') ||
        linkTab === tabId.replace('-tab', '') ||
        `${linkTab}-section` === tabId ||
        `${linkTab}-tab` === tabId;

      if (isMatch) {
        link.classList.add('active');
      } else {
        link.classList.remove('active');
      }
    });

    elements.tabPanes.forEach((pane) => {
      const isPaneMatch =
        pane.id === tabId ||
        pane.id === tabId.replace('-section', '') ||
        pane.id === tabId.replace('-tab', '') ||
        `${pane.id}-section` === tabId ||
        `${pane.id}-tab` === tabId;

      if (isPaneMatch) {
        pane.classList.add('active');
        pane.style.display = 'block';
      } else {
        pane.classList.remove('active');
        pane.style.display = 'none';
      }
    });

    const normalizedTab = resolveTabId(tabId);
    if (normalizedTab) {
      document.body.classList.add('menu-active');
      localStorage.setItem('cinema_active_tab', normalizedTab);
      const shortHash = normalizedTab.replace('-section', '');
      if (window.location.hash !== `#${shortHash}`) {
        history.replaceState(null, '', `#${shortHash}`);
      }
    }

    if (tabId.includes('vote') || tabId.includes('suggestion')) loadMovies();
    if (tabId.includes('popcorn') || tabId.includes('snack')) loadProducts();
    if (tabId.includes('history')) loadHistory();
    if (tabId.includes('stats')) {
      loadStats();
      loadAdminUsers();
    }
  }

  // ----------------- Movies & Suggestions -----------------

  async function loadMovies() {
    try {
      const res = await authFetch('/api/movies');
      const data = await res.json();
      state.movies = data.movies || [];
      renderMovies();
    } catch (err) {
      console.error('Failed to load movies', err);
      if (elements.moviesGrid) {
        elements.moviesGrid.innerHTML = `<div class="empty-state">Impossible de charger les suggestions.</div>`;
      }
    }
  }

  function renderMovies() {
    if (!elements.moviesGrid) return;

    const filteredMovies = state.movies.filter((m) => {
      const matchesGenre = state.activeGenre === 'all' ||
        (m.genre && m.genre.toLowerCase().includes(state.activeGenre.toLowerCase()));
      const searchable = `${m.title || ''} ${m.year || ''} ${m.genre || ''} ${m.suggested_by || ''}`.toLowerCase();
      const matchesSearch = !state.movieSearch || searchable.includes(state.movieSearch);
      return matchesGenre && matchesSearch;
    });

    if (filteredMovies.length === 0) {
      elements.moviesGrid.innerHTML = `
        <div class="empty-state">
          <h3>Aucune suggestion dans ce genre</h3>
          <p>Soyez le premier à proposer un film pour cette catégorie.</p>
        </div>`;
      return;
    }

    elements.moviesGrid.innerHTML = filteredMovies
      .map((m) => {
        const hasPoster = Boolean(m.poster_url);
        const adminControls = state.isAdmin
          ? `
            <div class="admin-movie-actions">
              <button class="btn-utility btn-admin-screen" data-movie-id="${m.id}" data-movie-title="${escapeHtml(m.title)}">
                Marquer projeté
              </button>
              <button class="btn-utility btn-admin-delete" data-movie-id="${m.id}" data-movie-title="${escapeHtml(m.title)}" title="Supprimer la suggestion">
                Supprimer
              </button>
            </div>
          `
          : '';

        return `
        <div class="movie-card" data-movie-id="${m.id}">
          <div class="movie-poster-wrapper">
              <img src="${escapeHtml(m.poster_url || 'visuals/logo_kinepolics_rounded.png')}"
                alt="${escapeHtml(hasPoster ? m.title : 'Affiche indisponible')}"
              class="movie-poster${hasPoster ? '' : ' poster-placeholder'}"
                 loading="lazy" />
            <div class="movie-overlay-badges">
              <span class="badge-genre">${escapeHtml(m.genre || 'Suggestion')}</span>
              ${m.runtime ? `<span class="badge-runtime">${escapeHtml(m.runtime)}</span>` : ''}
            </div>
          </div>

          <div class="movie-info">
            <div class="movie-title-row">
              <h3>${escapeHtml(m.title)}</h3>
              <span class="movie-meta">${m.year || ''}</span>
            </div>

            <div class="movie-top-badges">
              ${m.screened_count > 0 ? `<span class="badge-screened"> Projeté (${m.screened_count}x)</span>` : ''}
              ${m.suggested_by ? `<span class="badge-suggested-by"> Proposé par ${escapeHtml(m.suggested_by)}</span>` : ''}
            </div>

            <p class="movie-desc">${escapeHtml(m.synopsis || 'Aucun synopsis disponible.')}</p>

            ${adminControls}
          </div>
        </div>
      `;
      })
      .join('');

    elements.moviesGrid.querySelectorAll('.movie-poster:not(.poster-placeholder)').forEach((poster) => {
      poster.addEventListener('error', () => {
        poster.src = 'visuals/logo_kinepolics_rounded.png';
        poster.classList.add('poster-placeholder');
      }, { once: true });
    });

    if (state.isAdmin) {
      elements.moviesGrid.querySelectorAll('.btn-admin-delete').forEach((btn) => {
        btn.addEventListener('click', async (e) => {
          const id = e.currentTarget.dataset.movieId;
          const title = e.currentTarget.dataset.movieTitle;
          if (confirm(`Êtes-vous sûr de vouloir supprimer la suggestion « ${title} » ?`)) {
            await handleAdminDeleteMovie(id);
          }
        });
      });

      elements.moviesGrid.querySelectorAll('.btn-admin-screen').forEach((btn) => {
        btn.addEventListener('click', async (e) => {
          const id = e.currentTarget.dataset.movieId;
          const title = e.currentTarget.dataset.movieTitle;
          const defaultDate = new Date().toLocaleDateString('fr-FR');
          const date = prompt(`Date ou session de projection pour « ${title} » :`, defaultDate);
          if (date && date.trim()) {
            await handleAdminMoveToHistory(id, date.trim());
          }
        });
      });
    }
  }

  async function handleAdminDeleteMovie(movieId) {
    try {
      const res = await authFetch(`/api/admin/movies/${movieId}`, {
        method: 'DELETE',
      });
      const data = await res.json();
      if (!res.ok) {
        showToast(data.error || 'Erreur lors de la suppression.', 'error');
        return;
      }
      showToast(data.message || 'Suggestion supprimée !', 'success');
      loadMovies();
    } catch (err) {
      console.error(err);
      showToast('Erreur réseau.', 'error');
    }
  }

  async function handleAdminMoveToHistory(movieId, screeningDate) {
    try {
      const res = await authFetch(`/api/admin/movies/${movieId}/to-history`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ screening_date: screeningDate }),
      });
      const data = await res.json();
      if (!res.ok) {
        showToast(data.error || "Erreur lors de l'ajout à l'historique.", 'error');
        return;
      }
      showToast(data.message || 'Film ajouté à l\'historique des projections !', 'success');
      loadMovies();
      loadHistory();
    } catch (err) {
      console.error(err);
      showToast('Erreur réseau.', 'error');
    }
  }

  // ----------------- Snacks & Concession Stand -----------------

  async function loadProducts() {
    try {
      const res = await authFetch('/api/products');
      const data = await res.json();
      state.products = data.products || [];
      renderProducts();
    } catch (err) {
      console.error('Failed to load products', err);
      if (elements.snacksGrid) {
        elements.snacksGrid.innerHTML = `<div class="empty-state">Impossible de charger le menu popcorn.</div>`;
      }
    }
  }

  function getProductFlavor(prod) {
    if (prod.flavor && prod.flavor.trim()) return prod.flavor.trim();
    const lower = (prod.name || '').toLowerCase();
    if (lower.includes('sucré') || lower.includes('sucre')) return 'Sucré';
    if (lower.includes('salé') || lower.includes('sale')) return 'Salé';
    if (lower.includes('caramel')) return 'Caramel';
    return '';
  }

  function renderProducts() {
    if (!elements.snacksGrid) return;

    if (elements.adminAddProductBtn) {
      if (state.isAdmin) {
        elements.adminAddProductBtn.classList.remove('hidden');
      } else {
        elements.adminAddProductBtn.classList.add('hidden');
      }
    }

    const popcornSizes = ['Petit', 'Moyen', 'Grand'];
    const usedIds = new Set();

    const sizeCards = popcornSizes
      .map((size) => {
        const itemsForSize = state.products.filter(
          (p) => p.size === size || (p.name && p.name.toLowerCase().includes(size.toLowerCase()))
        );
        if (itemsForSize.length === 0) return null;

        itemsForSize.forEach((p) => usedIds.add(p.id));
        const price = Number(itemsForSize[0].price || 0);
        const primaryId = itemsForSize[0].id;

        const flavorsMap = new Map();
        itemsForSize.forEach((p) => {
          const flavor = getProductFlavor(p);
          if (flavor && !flavorsMap.has(flavor.toLowerCase())) {
            flavorsMap.set(flavor.toLowerCase(), { label: flavor, product: p });
          }
        });

        const flavorButtonsHtml =
          flavorsMap.size > 0
            ? Array.from(flavorsMap.values())
                .map(
                  ({ label, product }) =>
                    `<button type="button" class="btn btn-secondary btn-add-snack" data-add-id="${product.id}" style="flex: 1;">+ ${escapeHtml(label)}</button>`
                )
                .join('')
            : `<button type="button" class="btn btn-secondary btn-add-snack" data-add-id="${primaryId}" style="width: 100%;">+ Ajouter au panier</button>`;

        const adminActionsHtml = state.isAdmin
          ? `
            <div class="admin-snack-actions" style="display: flex; gap: 8px; margin-top: 10px; padding-top: 8px; border-top: 1px dashed var(--border-subtle);">
              <button type="button" class="btn-utility btn-edit-product" data-product-id="${primaryId}" style="flex: 1; font-size: 0.78rem; justify-content: center;">Modifier</button>
              <button type="button" class="btn-utility btn-delete-product" data-product-ids="${itemsForSize.map((p) => p.id).join(',')}" style="flex: 1; font-size: 0.78rem; justify-content: center; color: #7c2626; border-color: #78272f;">Supprimer</button>
            </div>
          `
          : '';

        return `
          <div class="snack-card" data-size="${escapeHtml(size)}">
            <div class="snack-header">
              <span class="snack-price-tag">€${price.toFixed(2)}</span>
            </div>
            <h3 class="snack-name">${escapeHtml(size)}</h3>
            <div class="snack-flavor-actions" style="display: flex; gap: 8px; flex-wrap: wrap; margin-top: 1rem;">
              ${flavorButtonsHtml}
            </div>
            ${adminActionsHtml}
          </div>
        `;
      })
      .filter(Boolean);

    const remainingProducts = state.products.filter((p) => !usedIds.has(p.id));

    const otherCards = remainingProducts.map((prod) => {
      const price = Number(prod.price || 0);
      const flavor = getProductFlavor(prod);
      const buttonLabel = flavor ? `+ ${escapeHtml(flavor)}` : '+ Ajouter au panier';

      const adminActionsHtml = state.isAdmin
        ? `
          <div class="admin-snack-actions" style="display: flex; gap: 8px; margin-top: 10px; padding-top: 8px; border-top: 1px dashed var(--border-subtle);">
            <button type="button" class="btn-utility btn-edit-product" data-product-id="${prod.id}" style="flex: 1; font-size: 0.78rem; justify-content: center;">Modifier</button>
            <button type="button" class="btn-utility btn-delete-product" data-product-ids="${prod.id}" style="flex: 1; font-size: 0.78rem; justify-content: center; color: #7c2626; border-color: #78272f;">Supprimer</button>
          </div>
        `
        : '';

      return `
        <div class="snack-card" data-product-id="${prod.id}">
          <div class="snack-header">
            <span class="snack-price-tag">€${price.toFixed(2)}</span>
          </div>
          <h3 class="snack-name">${escapeHtml(prod.name)}</h3>
          <div class="snack-flavor-actions" style="display: flex; gap: 8px; margin-top: 1rem;">
            <button type="button" class="btn btn-secondary btn-add-snack" data-add-id="${prod.id}" style="width: 100%;">${buttonLabel}</button>
          </div>
          ${adminActionsHtml}
        </div>
      `;
    });

    const combined = [...sizeCards, ...otherCards];
    elements.snacksGrid.innerHTML =
      combined.length > 0
        ? combined.join('')
        : `<div class="empty-state">Aucun produit disponible pour le moment.</div>`;

    elements.snacksGrid.querySelectorAll('.btn-add-snack').forEach((btn) => {
      btn.addEventListener('click', (e) => {
        const prodId = parseInt(e.currentTarget.dataset.addId, 10);
        addToCart(prodId);
      });
    });

    if (state.isAdmin) {
      elements.snacksGrid.querySelectorAll('.btn-edit-product').forEach((btn) => {
        btn.addEventListener('click', (e) => {
          const prodId = parseInt(e.currentTarget.dataset.productId, 10);
          openEditProductModal(prodId);
        });
      });

      elements.snacksGrid.querySelectorAll('.btn-delete-product').forEach((btn) => {
        btn.addEventListener('click', async (e) => {
          const ids = (e.currentTarget.dataset.productIds || '')
            .split(',')
            .map((v) => parseInt(v, 10))
            .filter((n) => !isNaN(n));
          if (ids.length && confirm('Voulez-vous vraiment supprimer ce produit du catalogue ?')) {
            for (const id of ids) {
              await handleAdminDeleteProduct(id);
            }
          }
        });
      });
    }
  }

  function renderFlavorChips() {
    if (!elements.adminFlavorChips) return;
    const existingFlavors = new Set(['Sucré', 'Salé', 'Caramel']);
    state.products.forEach((p) => {
      const f = getProductFlavor(p);
      if (f) existingFlavors.add(f);
    });

    const currentVal = elements.adminProductFlavor ? elements.adminProductFlavor.value.trim() : '';

    elements.adminFlavorChips.innerHTML = Array.from(existingFlavors)
      .map((flavor) => {
        const active = currentVal.toLowerCase() === flavor.toLowerCase();
        return `<button type="button" class="btn-utility flavor-chip-btn" data-flavor="${escapeHtml(flavor)}" style="font-size: 0.75rem; padding: 4px 10px; ${active ? 'background: var(--btn-bg); color: var(--text-light);' : ''}">${escapeHtml(flavor)}</button>`;
      })
      .join('');

    elements.adminFlavorChips.querySelectorAll('.flavor-chip-btn').forEach((chip) => {
      chip.addEventListener('click', () => {
        if (elements.adminProductFlavor) {
          elements.adminProductFlavor.value = chip.dataset.flavor;
        }
        renderFlavorChips();
      });
    });
  }

  function bindAddFlavorControl() {
    if (!elements.adminAddFlavorBtn || !elements.adminNewFlavorInput) return;
    const addFlavor = () => {
      const raw = elements.adminNewFlavorInput.value.trim();
      if (!raw) return;
      const formatted = raw.charAt(0).toUpperCase() + raw.slice(1);
      if (elements.adminProductFlavor) {
        elements.adminProductFlavor.value = formatted;
      }
      elements.adminNewFlavorInput.value = '';
      renderFlavorChips();
    };

    elements.adminAddFlavorBtn.addEventListener('click', addFlavor);
    elements.adminNewFlavorInput.addEventListener('keydown', (e) => {
      if (e.key === 'Enter') {
        e.preventDefault();
        addFlavor();
      }
    });
  }

  function openAddProductModal() {
    if (elements.adminProductForm) elements.adminProductForm.reset();
    if (elements.adminProductId) elements.adminProductId.value = '';
    if (elements.adminProductFlavor) elements.adminProductFlavor.value = '';
    if (elements.adminNewFlavorInput) elements.adminNewFlavorInput.value = '';
    if (elements.adminProductModalTitle) elements.adminProductModalTitle.textContent = 'Nouveau Produit';
    renderFlavorChips();
    if (elements.adminProductModal) elements.adminProductModal.classList.remove('hidden');
  }

  function openEditProductModal(productId) {
    const prod = state.products.find((p) => p.id === productId);
    if (!prod) return;

    if (elements.adminProductId) elements.adminProductId.value = prod.id;
    if (elements.adminProductName) elements.adminProductName.value = prod.name || '';
    if (elements.adminProductPrice) elements.adminProductPrice.value = prod.price ?? 0;
    if (elements.adminProductFlavor) elements.adminProductFlavor.value = getProductFlavor(prod);
    if (elements.adminNewFlavorInput) elements.adminNewFlavorInput.value = '';
    if (elements.adminProductSize) elements.adminProductSize.value = prod.size || '';

    if (elements.adminProductModalTitle) {
      elements.adminProductModalTitle.textContent = `Modifier « ${prod.name} »`;
    }

    renderFlavorChips();
    if (elements.adminProductModal) elements.adminProductModal.classList.remove('hidden');
  }

  function closeProductModal() {
    if (elements.adminProductModal) elements.adminProductModal.classList.add('hidden');
  }

  async function handleAdminProductSubmit(e) {
    e.preventDefault();

    const id = elements.adminProductId ? elements.adminProductId.value : '';
    const name = elements.adminProductName ? elements.adminProductName.value.trim() : '';
    const price = elements.adminProductPrice ? parseFloat(elements.adminProductPrice.value) : 0;
    const pendingNewFlavor = elements.adminNewFlavorInput ? elements.adminNewFlavorInput.value.trim() : '';
    const flavorInputVal = elements.adminProductFlavor ? elements.adminProductFlavor.value.trim() : '';
    const flavor = pendingNewFlavor || flavorInputVal;
    const size = elements.adminProductSize ? elements.adminProductSize.value.trim() : '';

    if (!name || isNaN(price)) {
      showToast('Veuillez renseigner un nom et un prix valide.', 'error');
      return;
    }

    const payload = { name, price, flavor, size };

    try {
      const endpoint = id ? `/api/admin/products/${id}` : '/api/admin/products';
      const method = id ? 'PATCH' : 'POST';

      const res = await authFetch(endpoint, {
        method,
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
      });

      const data = await res.json();
      if (!res.ok) {
        showToast(data.error || 'Erreur lors de la sauvegarde du produit.', 'error');
        return;
      }

      showToast(data.message || 'Produit enregistré avec succès.', 'success');
      closeProductModal();
      loadProducts();
    } catch (err) {
      console.error(err);
      showToast('Erreur réseau.', 'error');
    }
  }

  async function handleAdminDeleteProduct(productId) {
    try {
      const res = await authFetch(`/api/admin/products/${productId}`, {
        method: 'DELETE',
      });
      const data = await res.json();
      if (!res.ok) {
        showToast(data.error || 'Erreur lors de la suppression.', 'error');
        return;
      }
      showToast(data.message || 'Produit supprimé.', 'success');
      loadProducts();
    } catch (err) {
      console.error(err);
      showToast('Erreur réseau.', 'error');
    }
  }

  // ----------------- Cart Management -----------------

  function addToCart(productId) {
    const product = state.products.find((p) => p.id === productId);
    if (!product) return;

    const existing = state.cart.find((it) => it.product_id === productId);
    if (existing) {
      existing.quantity += 1;
    } else {
      state.cart.push({
        product_id: product.id,
        name: product.name,
        price: product.price,
        quantity: 1,
      });
    }

    saveCart();
    updateCartUI();
    showToast(`Ajouté : 1x ${product.name}`, 'info');
  }

  function updateQuantity(productId, delta) {
    const item = state.cart.find((it) => it.product_id === productId);
    if (!item) return;

    item.quantity += delta;
    if (item.quantity <= 0) {
      state.cart = state.cart.filter((it) => it.product_id !== productId);
    }

    saveCart();
    updateCartUI();
  }

  function saveCart() {
    localStorage.setItem('cinema_cart', JSON.stringify(state.cart));
  }

  function updateCartUI() {
    const totalCount = state.cart.reduce((sum, it) => sum + it.quantity, 0);
    const totalPrice = state.cart.reduce((sum, it) => sum + it.price * it.quantity, 0);

    if (elements.headerCartCount) elements.headerCartCount.textContent = totalCount;
    if (elements.cartTotalDisplay) elements.cartTotalDisplay.textContent = `€${totalPrice.toFixed(2)}`;

    if (elements.openCartBtn) {
      if (totalCount > 0) {
        elements.openCartBtn.classList.remove('hidden');
      } else {
        elements.openCartBtn.classList.add('hidden');
      }
    }

    if (elements.placeOrderBtn) elements.placeOrderBtn.disabled = totalCount === 0;

    if (!elements.cartItemsList) return;

    if (state.cart.length === 0) {
      elements.cartItemsList.innerHTML = `
        <div class="empty-cart-message">
          <p>Votre panier de popcorn est vide.</p>
        </div>
      `;
    } else {
      elements.cartItemsList.innerHTML = state.cart
        .map(
          (it) => `
        <div class="cart-item-row">
          <div class="cart-item-info">
            <div class="cart-item-title" style="font-weight: 600;">${escapeHtml(it.name)}</div>
          </div>
          <div class="cart-qty-controls">
            <button class="qty-btn btn-qty-minus" data-qty-id="${it.product_id}" data-delta="-1">−</button>
            <span class="cart-item-qty">${it.quantity}</span>
            <button class="qty-btn btn-qty-plus" data-qty-id="${it.product_id}" data-delta="1">+</button>
            <button class="btn-remove-item" data-remove-id="${it.product_id}" title="Supprimer">Supprimer</button>
          </div>
        </div>
      `
        )
        .join('');

      elements.cartItemsList.querySelectorAll('.qty-btn').forEach((btn) => {
        btn.addEventListener('click', (e) => {
          const id = parseInt(e.currentTarget.dataset.qtyId, 10);
          const delta = parseInt(e.currentTarget.dataset.delta, 10);
          updateQuantity(id, delta);
        });
      });

      elements.cartItemsList.querySelectorAll('.btn-remove-item').forEach((btn) => {
        btn.addEventListener('click', (e) => {
          const id = parseInt(e.currentTarget.dataset.removeId, 10);
          removeFromCart(id);
        });
      });
    }
  }

  function removeFromCart(productId) {
    state.cart = state.cart.filter((it) => it.product_id !== productId);
    saveCart();
    updateCartUI();
    showToast('Produit retiré du panier', 'info');
  }

  function openCart() {
    if (state.username && elements.checkoutNameInput && !elements.checkoutNameInput.value) {
      elements.checkoutNameInput.value = state.username;
    }
    if (elements.cartBackdrop) elements.cartBackdrop.classList.remove('hidden');
    if (elements.cartDrawer) elements.cartDrawer.classList.add('open');
  }

  function closeCart() {
    if (elements.cartBackdrop) elements.cartBackdrop.classList.add('hidden');
    if (elements.cartDrawer) elements.cartDrawer.classList.remove('open');
  }

  async function handlePlaceOrder() {
    if (!state.user || !state.token) {
      showToast('Vous devez être connecté pour passer une commande !', 'info');
      openAuthModal('login');
      return;
    }

    if (state.cart.length === 0) {
      showToast('Votre panier est vide.', 'error');
      return;
    }

    const paymentRadio = document.querySelector('input[name="payment-method"]:checked');
    const paymentMethod = paymentRadio ? paymentRadio.value : 'carte';

    if (elements.placeOrderBtn) {
      elements.placeOrderBtn.disabled = true;
      elements.placeOrderBtn.textContent = 'Génération de la commande...';
    }

    try {
      const payload = {
        customer_name: state.username,
        payment_method: paymentMethod,
        items: state.cart.map((it) => ({
          product_id: it.product_id,
          quantity: it.quantity,
        })),
      };

      const res = await authFetch('/api/orders', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
      });

      const data = await res.json();
      if (!res.ok) {
        showToast(data.error || 'Erreur lors de la commande.', 'error');
        if (elements.placeOrderBtn) {
          elements.placeOrderBtn.disabled = false;
          elements.placeOrderBtn.textContent = 'Valider et payer';
        }
        return;
      }

      const order = data.order;
      state.cart = [];
      saveCart();
      updateCartUI();
      closeCart();

      if (elements.successOrderCode) elements.successOrderCode.textContent = order.order_code;
      if (elements.successCustomerName) elements.successCustomerName.textContent = order.customer_name;
      if (elements.successTotalPrice) elements.successTotalPrice.textContent = `€${order.total_price.toFixed(2)}`;
      if (elements.successItemsList) {
        elements.successItemsList.innerHTML = order.items
          .map(
            (it) => `
          <div class="ticket-detail-row">
            <span>${it.quantity}x ${escapeHtml(it.product_name)}</span>
            <span>€${(it.unit_price * it.quantity).toFixed(2)}</span>
          </div>
        `
          )
          .join('');
      }

      showToast(`Commande passée (Paiement : ${paymentMethod.toUpperCase()})`, 'success');
      if (elements.orderSuccessModal) elements.orderSuccessModal.classList.remove('hidden');
    } catch (err) {
      console.error(err);
      showToast('Erreur réseau lors de la commande.', 'error');
    } finally {
      if (elements.placeOrderBtn) {
        elements.placeOrderBtn.disabled = false;
        elements.placeOrderBtn.textContent = 'Valider et payer';
      }
    }
  }

  // Helper : Vérifie si la date de projection est dans la semaine en cours (du Lundi au Dimanche)
  function isScreeningInCurrentWeek(dateStr) {
    if (!dateStr) return false;

    let screeningDate;

    if (typeof dateStr === 'string' && dateStr.includes('/')) {
      const parts = dateStr.split('/');
      if (parts.length === 3) {
        const day = parseInt(parts[0], 10);
        const month = parseInt(parts[1], 10) - 1;
        let year = parseInt(parts[2], 10);
        if (year < 100) year += 2000;
        screeningDate = new Date(year, month, day);
      }
    } else {
      screeningDate = new Date(dateStr);
    }

    if (!screeningDate || isNaN(screeningDate.getTime())) return false;

    const now = new Date();
    const dayOfWeek = now.getDay();
    const distanceToMonday = dayOfWeek === 0 ? -6 : 1 - dayOfWeek;

    const monday = new Date(now);
    monday.setDate(now.getDate() + distanceToMonday);
    monday.setHours(0, 0, 0, 0);

    const sunday = new Date(monday);
    sunday.setDate(monday.getDate() + 6);
    sunday.setHours(23, 59, 59, 999);

    return screeningDate >= monday && screeningDate <= sunday;
  }

  // ----------------- Historique des Projections (LetterboCS) -----------------

  async function loadHistory() {
    const container = elements.historyList;
    if (!container) return;

    try {
      const res = await authFetch('/api/history');
      const data = await res.json();
      state.screenings = data.screenings || [];
      renderHistory();
    } catch (err) {
      console.error('Erreur chargement historique', err);
      container.innerHTML = `<div class="empty-state">Impossible de charger l'historique des projections.</div>`;
    }
  }

  function renderHistory() {
    const container = elements.historyList;
    if (!container) return;

    if (state.screenings.length === 0) {
      container.innerHTML = `
        <div class="empty-state">
          <h3>Aucun film dans l'historique pour l'instant</h3>
        </div>`;
      return;
    }

    container.innerHTML = state.screenings
      .map((item) => {
        const avg = item.avg_rating !== null && item.avg_rating !== undefined ? Number(item.avg_rating) : 0;
        const reviewCount = item.review_count || 0;

        let starsHtml = '';
        for (let i = 1; i <= 10; i++) {
          if (reviewCount > 0 && avg >= i - 0.25) {
            starsHtml += '<span class="history-star full">★</span>';
          } else if (reviewCount > 0 && avg >= i - 0.75) {
            starsHtml += '<span class="history-star half">★</span>';
          } else {
            starsHtml += '<span class="history-star">★</span>';
          }
        }

        const formattedAvg = Number.isInteger(avg) ? avg : avg.toFixed(1);
        const displayDate = item.screening_date && item.screening_date.trim() !== ''
          ? item.screening_date
          : '?/?/?';
        const dateHtml = `<span class="history-date">${escapeHtml(displayDate)}</span>`;

        const buttonHtml = `<button class="btn-rate-movie" data-movie-id="${item.movie_id}" data-movie-title="${escapeHtml(item.title)}">
          Donner mon avis
        </button>`;

        const wordsHtml =
          item.words && item.words.length > 0
            ? item.words
                .map(
                  (w) =>
                    `<span class="history-word-tag">${escapeHtml(w.word)} ${w.count > 1 ? `(${w.count})` : ''}</span>`
                )
                .join('')
            : `<span style="color: var(--text-muted); font-size: 0.8rem; font-style: italic;">Pas encore de mots partagés.</span>`;

        return `
        <div class="history-card" data-screening-id="${item.screening_id}" data-movie-id="${item.movie_id}">
          <div class="history-header">
            <h3 class="history-movie-title">${escapeHtml(item.title)}</h3>
            <div class="history-header-right">
              ${dateHtml}
              ${buttonHtml}
            </div>
          </div>

          <div class="history-rating-row">
            <span class="history-stars">${starsHtml}</span>
            <span class="history-score">${reviewCount > 0 ? `${formattedAvg} / 10` : ''}</span>
            <span style="color: var(--text-muted); font-size: 0.85rem;">(${reviewCount})</span>
          </div>

          <div class="history-wordcloud-box" style="margin-top: 12px;">
            <div class="wordcloud-tags-container" style="display: flex; flex-wrap: wrap; gap: 6px;">
              ${wordsHtml}
            </div>
          </div>
        </div>
        `;
      })
      .join('');

    container.querySelectorAll('.btn-rate-movie').forEach((btn) => {
      btn.addEventListener('click', (e) => {
        const movieId = e.currentTarget.dataset.movieId;
        const title = e.currentTarget.dataset.movieTitle;
        openReviewModal(movieId, title);
      });
    });
  }

  function openReviewModal(movieId, movieTitle) {
    if (!state.token) {
      showToast('Veuillez vous connecter pour noter un film !', 'info');
      openAuthModal('login');
      return;
    }

    if (elements.reviewMovieId) elements.reviewMovieId.value = movieId;
    if (elements.reviewMovieTitle) elements.reviewMovieTitle.textContent = `Donner mon avis sur « ${movieTitle} »`;
    if (elements.reviewTextInput) elements.reviewTextInput.value = '';
    if (elements.reviewWordInput) elements.reviewWordInput.value = '';

    setReviewRating(7.5);

    if (elements.reviewModal) elements.reviewModal.classList.remove('hidden');
  }

  function setReviewRating(rating) {
    const clamped = Math.max(0, Math.min(10, Math.round(rating * 2) / 2));
    state.selectedReviewRating = clamped;

    if (elements.reviewRatingValue) elements.reviewRatingValue.value = clamped;
    if (elements.starPickerLabel) {
      const formatted = Number.isInteger(clamped) ? clamped : clamped.toFixed(1);
      elements.starPickerLabel.textContent = `${formatted} / 10`;
    }

    if (!elements.starPicker) return;

    elements.starPicker.querySelectorAll('.star-item').forEach((star) => {
      const index = parseInt(star.dataset.index, 10);
      star.classList.remove('full', 'half');

      if (clamped >= index) {
        star.classList.add('full');
      } else if (clamped >= index - 0.5) {
        star.classList.add('half');
      }
    });
  }

  function closeReviewModal() {
    if (elements.reviewModal) elements.reviewModal.classList.add('hidden');
  }

  async function handleReviewSubmit(e) {
    e.preventDefault();

    const movieId = elements.reviewMovieId ? parseInt(elements.reviewMovieId.value, 10) : null;
    const rating = state.selectedReviewRating || 5;
    const reviewText = elements.reviewTextInput ? elements.reviewTextInput.value.trim() : '';
    const word = elements.reviewWordInput ? elements.reviewWordInput.value.trim() : '';

    if (!movieId) {
      showToast('Film introuvable.', 'error');
      return;
    }

    try {
      const reviewPayload = {
        movie_id: movieId,
        reviewer_name: state.username,
        rating: rating,
        review_text: reviewText || undefined,
      };

      const res = await authFetch('/api/reviews', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(reviewPayload),
      });

      const data = await res.json();
      if (!res.ok) {
        showToast(data.error || "Erreur lors de l'envoi de votre avis.", 'error');
        return;
      }

      if (word) {
        await authFetch('/api/wordcloud', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            movie_id: movieId,
            word: word,
            contributor_name: state.username,
          }),
        });
      }

      showToast(data.message || 'Merci pour votre avis !', 'success');
      closeReviewModal();
      loadHistory();
    } catch (err) {
      console.error(err);
      showToast('Erreur réseau.', 'error');
    }
  }

  // ----------------- Statistiques & Administration des Comptes -----------------

  async function loadStats() {
    if (!elements.leaderboardReviewers && !elements.leaderboardBuyers && !elements.leaderboardSuggesters) return;

    try {
      const res = await authFetch('/api/stats/leaderboard');
      const data = await res.json();
      if (!res.ok) return;
      renderStats(data);
    } catch (err) {
      console.error('Erreur chargement statistiques', err);
      const errHtml = '<div class="stats-empty">Impossible de charger les statistiques.</div>';
      if (elements.leaderboardReviewers) elements.leaderboardReviewers.innerHTML = errHtml;
      if (elements.leaderboardBuyers) elements.leaderboardBuyers.innerHTML = errHtml;
      if (elements.leaderboardSuggesters) elements.leaderboardSuggesters.innerHTML = errHtml;
    }
  }

  function renderRankList(container, items, metricFormatter, emptyMessage) {
    if (!container) return;
    if (!items || items.length === 0) {
      container.innerHTML = `<div class="stats-empty">${escapeHtml(emptyMessage)}</div>`;
      return;
    }

    container.innerHTML = items
      .map((item, idx) => {
        const rank = idx + 1;
        const name = escapeHtml(item.display_name || item.name || 'Anonyme');
        const metric = escapeHtml(metricFormatter(item));
        return `
          <div class="stats-rank-row ${rank === 1 ? 'is-top' : ''}">
            <div class="stats-rank-left">
              <span class="stats-rank-pos">#${rank}</span>
              <span class="stats-rank-name">${name}</span>
            </div>
            <span class="stats-rank-metric">${metric}</span>
          </div>
        `;
      })
      .join('');
  }

  function renderStats(data) {
    const general = data.general || {};
    if (elements.kpiScreenings) elements.kpiScreenings.textContent = general.total_screenings ?? 0;
    if (elements.kpiUsers) elements.kpiUsers.textContent = general.total_users ?? 0;
    if (elements.kpiReviewers) elements.kpiReviewers.textContent = general.unique_reviewers ?? 0;

    if (elements.kpiRevenueCard) {
      if (state.isAdmin && general.total_revenue !== undefined) {
        elements.kpiRevenueCard.classList.remove('hidden');
        if (elements.kpiRevenue) elements.kpiRevenue.textContent = `€${Number(general.total_revenue || 0).toFixed(2)}`;
      } else {
        elements.kpiRevenueCard.classList.add('hidden');
        if (elements.kpiRevenue) elements.kpiRevenue.textContent = '-';
      }
    }

    renderRankList(
      elements.leaderboardReviewers,
      data.top_cinephiles || [],
      (item) => {
        const count = item.movies_reviewed || 0;
        const label = count > 1 ? 'films' : 'film';
        return `${count} ${label} (moy. ${item.avg_rating}/10)`;
      },
      'Aucune critique enregistrée pour le moment.'
    );

    renderRankList(
      elements.leaderboardBuyers,
      data.top_buyers || [],
      (item) => {
        const count = item.order_count || 0;
        const cmdLabel = count > 1 ? 'commandes' : 'commande';
        return `€${Number(item.total_spent || 0).toFixed(2)} (${count} ${cmdLabel})`;
      },
      'Aucune commande de popcorn enregistrée.'
    );

    renderRankList(
      elements.leaderboardSuggesters,
      data.top_suggesters || [],
      (item) => {
        const count = item.suggestions_count || 0;
        return `${count} ${count > 1 ? 'films' : 'film'}`;
      },
      'Aucune suggestion attribuée pour le moment.'
    );
  }

  async function loadAdminUsers() {
    if (!elements.adminUsersPanel || !elements.adminUsersList || !elements.adminSidebarStack) return;

    if (!state.isAdmin || !state.token) {
      elements.adminSidebarStack?.classList.add('hidden');
      if (elements.adminModeBar && state.token) {
        elements.adminModeBar.classList.remove('hidden');
        elements.adminModeBar.querySelectorAll('[data-admin-mode="users"], [data-admin-mode="treasury"]').forEach((button) => button.classList.add('hidden'));
        elements.adminModeBar.querySelector('[data-admin-mode="orders"]')?.classList.remove('hidden');
      } else {
        elements.adminModeBar?.classList.add('hidden');
      }
      exitAdminMode(false);
      return;
    }

    elements.adminSidebarStack?.classList.add('hidden');
    elements.adminModeHost?.classList.add('hidden');
    elements.adminModeBar?.classList.remove('hidden');
    elements.adminModeBar?.querySelectorAll('[data-admin-mode]').forEach((button) => button.classList.remove('hidden'));
    elements.adminUsersPanel.classList.remove('hidden');
    elements.adminTreasuryPanel?.classList.remove('hidden');
    loadAdminTreasury();

    try {
      const res = await authFetch('/api/admin/users');
      const data = await res.json();
      if (!res.ok) {
        elements.adminUsersList.innerHTML = `<div class="stats-empty" style="padding: 1rem;">${escapeHtml(data.error || 'Accès refusé.')}</div>`;
        return;
      }
      renderAdminUsers(data.users || []);
    } catch (err) {
      console.error('Erreur chargement utilisateurs', err);
      elements.adminUsersList.innerHTML = '<div class="stats-empty" style="padding: 1rem;">Impossible de charger la liste des comptes.</div>';
    }
  }

  async function loadAdminTreasury() {
    if (!elements.adminTreasuryList || !state.isAdmin || !state.token) return;
    if (elements.adminRefillDate && !elements.adminRefillDate.value) {
      elements.adminRefillDate.value = new Date().toLocaleDateString('en-CA');
    }

    try {
      const res = await authFetch('/api/admin/treasury');
      const data = await res.json();
      if (!res.ok) throw new Error(data.error || 'Accès refusé.');
      state.treasuryOrders = data.orders || [];
      state.treasuryRefills = data.refills || [];
      renderAdminTreasury(state.treasuryOrders, state.treasuryRefills);
    } catch (err) {
      console.error('Erreur chargement trésorerie', err);
      elements.adminTreasuryList.innerHTML = '<div class="stats-empty" style="padding: 1rem;">Impossible de charger la trésorerie.</div>';
    }
  }

  function closeAdminRefillModal() {
    elements.adminRefillModal?.classList.add('hidden');
    state.editingTreasuryRefillId = null;
    elements.adminRefillForm?.reset();
    elements.adminRefillModalTitle.textContent = 'ENREGISTRER UNE DÉPENSE';
    elements.adminRefillSubmit.textContent = 'Ajouter la dépense';
  }

  function openTreasuryRefillModal(refill = null) {
    state.editingTreasuryRefillId = refill ? refill.id : null;
    elements.adminRefillForm.reset();
    elements.adminRefillDescription.value = refill ? refill.description : '';
    elements.adminRefillAmount.value = refill ? Number(refill.amount).toFixed(2) : '';
    elements.adminRefillDate.value = refill ? refill.refill_date : localDateInputValue();
    elements.adminRefillModalTitle.textContent = refill ? 'MODIFIER LA DÉPENSE' : 'ENREGISTRER UNE DÉPENSE';
    elements.adminRefillSubmit.textContent = refill ? 'Enregistrer les modifications' : 'Ajouter la dépense';
    elements.adminRefillModal.classList.remove('hidden');
  }

  function formatEuros(amount) {
    return Number(amount || 0).toLocaleString('fr-FR', { style: 'currency', currency: 'EUR' });
  }
  function localDateInputValue() {
    const now = new Date();
    const month = String(now.getMonth() + 1).padStart(2, '0');
    const day = String(now.getDate()).padStart(2, '0');
    return `${now.getFullYear()}-${month}-${day}`;
  }
  elements.adminRefillDate.value = localDateInputValue();

  function renderAdminTreasury(orders, refills = []) {
    const groups = new Map();

    orders.forEach((order) => {
      const projectionDate = order.projection_date || '';
      if (!groups.has(projectionDate)) groups.set(projectionDate, { orders: [], refills: [] });
      groups.get(projectionDate).orders.push(order);
    });

    refills.forEach((refill) => {
      const refillDate = refill.refill_date || '';
      if (!groups.has(refillDate)) groups.set(refillDate, { orders: [], refills: [] });
      groups.get(refillDate).refills.push(refill);
    });

    if (!groups.size) {
      elements.adminTreasuryList.innerHTML = '<div class="stats-empty" style="padding: 1rem;">Aucune activité enregistrée.</div>';
    } else {
      elements.adminTreasuryList.innerHTML = [...groups.entries()]
        .sort(([dateA], [dateB]) => dateB.localeCompare(dateA))
        .map(([dateKey, day]) => {
          const sold = day.orders.reduce((sum, order) => sum + Number(order.total_price || 0), 0);
          const expense = day.refills.reduce((sum, refill) => sum + Number(refill.amount || 0), 0);
          const dateLabel = dateKey ? new Date(`${dateKey}T12:00:00`).toLocaleDateString('fr-FR') : 'Date à définir';

          const orderRows = day.orders.map((order) => {
            const itemDetails = (order.items || []).map((item) =>
              `${escapeHtml(item.product_name)} × ${item.quantity}`
            ).join(' · ');
            const status = order.is_paid ? 'Encaissée' : 'À encaisser';
            const paidAmount = order.is_paid ? Number(order.total_price || 0) : 0;

            return `
              <div class="treasury-order-row">
                <div class="treasury-order-person">
                  <strong>${escapeHtml(order.customer_name)}</strong>
                  <small>${itemDetails || 'Détail indisponible'}</small>
                </div>
                <div class="treasury-order-status ${order.is_paid ? 'is-paid' : 'is-pending'}">${status}</div>
                <strong class="treasury-order-paid">${formatEuros(paidAmount)}</strong>
              </div>`;
          }).join('');

          const refillRows = day.refills.map((refill) => `
            <div class="treasury-refill-row treasury-refill-row-negative">
              <div class="treasury-refill-main">
                <span class="treasury-refill-description"><strong>${escapeHtml(refill.description)}</strong><small>Dépense</small></span>
                ${state.isAdmin ? `<button type="button" class="treasury-refill-edit" data-refill-id="${refill.id}">Modifier</button>` : ''}
              </div>
              <strong class="treasury-refill-amount">− ${formatEuros(refill.amount)}</strong>
            </div>`).join('');

          let summaryAmount = '';
          if (day.refills.length && !day.orders.length) {
            summaryAmount = `<strong class="treasury-expense-negative">− ${formatEuros(expense)}</strong>`;
          } else if (expense > 0) {
            summaryAmount = `<span class="treasury-day-amounts"><strong>${formatEuros(sold)}</strong><strong class="treasury-expense-negative">− ${formatEuros(expense)}</strong></span>`;
          } else {
            summaryAmount = `<strong>${formatEuros(sold)}</strong>`;
          }

          return `
            <details class="treasury-day-group">
              <summary class="treasury-day-summary">
                <span class="treasury-day-label"><span class="treasury-day-chevron" aria-hidden="true">▸</span><strong>${escapeHtml(dateLabel)}</strong></span>
                ${summaryAmount}
              </summary>
              <div class="treasury-day-details">
                ${orderRows}${refillRows}
              </div>
            </details>`;
        }).join('');
    }

    const paidSales = orders.reduce((sum, order) => sum + (order.is_paid ? Number(order.total_price || 0) : 0), 0);
    const totalExpenses = refills.reduce((sum, refill) => sum + Number(refill.amount || 0), 0);
    const profit = paidSales - totalExpenses;
    if (elements.treasuryProfit) {
      elements.treasuryProfit.innerHTML = `Bénéfices : <strong class="${profit < 0 ? 'treasury-expense-negative' : ''}">${profit < 0 ? '− ' : ''}${formatEuros(Math.abs(profit))}</strong>`;
    }
  }

  async function saveCurrentOrderUpdates(orderId, updates) {
    try {
      const res = await authFetch(`/api/orders/${orderId}`, {
        method: 'PATCH',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(updates),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.error || 'Modification impossible.');
      await loadAdminTreasury();
      renderCurrentOrders();
      showToast('Statut de la commande mis à jour.', 'success');
    } catch (err) {
      console.error(err);
      showToast(err.message || 'Modification impossible.', 'error');
      await loadAdminTreasury();
      renderCurrentOrders();
    }
  }

  function getCurrentOrderProgress(order) {
    if (order.is_delivered) return 3;
    if (order.status === 'prepared') return 2;
    if (order.status === 'preparing') return 1;
    return 0;
  }

  async function handleCurrentOrderActionClick(event) {
    const cancelButton = event.target.closest('.order-cancel-toggle');
    if (cancelButton) {
      if (!state.isAdmin) return;
      const isCancelled = cancelButton.getAttribute('aria-pressed') === 'true';
      await saveCurrentOrderUpdates(cancelButton.dataset.orderId, {
        status: isCancelled ? 'pending' : 'cancelled',
        is_delivered: false,
      });
      return;
    }

    const paymentButton = event.target.closest('.order-payment-toggle');
    if (paymentButton) {
      await saveCurrentOrderUpdates(paymentButton.dataset.orderId, {
        is_paid: paymentButton.getAttribute('aria-pressed') !== 'true',
      });
      return;
    }

    const stepButton = event.target.closest('.order-step-toggle');
    if (!stepButton) return;

    const order = state.treasuryOrders.find(
      (candidate) => String(candidate.id) === stepButton.dataset.orderId
    );
    if (!order) return;

    const currentProgress = getCurrentOrderProgress(order);
    let updates;
    if (stepButton.dataset.step === 'preparing') {
      updates = currentProgress >= 1
        ? { status: 'pending', is_delivered: false }
        : { status: 'preparing' };
    } else if (stepButton.dataset.step === 'prepared') {
      updates = currentProgress >= 2
        ? { status: 'preparing', is_delivered: false }
        : { status: 'prepared' };
    } else if (stepButton.dataset.step === 'delivered') {
      updates = order.is_delivered
        ? { is_delivered: false }
        : { status: 'prepared', is_delivered: true };
    } else {
      return;
    }

    await saveCurrentOrderUpdates(order.id, updates);
  }

  function renderCurrentOrders() {
    if (!elements.adminModeViewHost) return;

    const orders = state.treasuryOrders || [];
    const isCancelled = (order) =>
      ['cancelled', 'canceled'].includes(String(order.status || '').toLowerCase());
    const activeOrders = orders.filter((order) => !order.is_delivered && !isCancelled(order));
    const ordersToPrepare = orders.filter((order) =>
      !order.is_delivered
      && order.status !== 'prepared'
      && !isCancelled(order)
    );
    const preparationTotals = new Map();
    let preparationItemCount = 0;

    ordersToPrepare.forEach((order) => {
      (order.items || []).forEach((item) => {
        const quantity = Number(item.quantity || 0);
        const productName = item.product_name || 'Produit';
        preparationItemCount += quantity;
        preparationTotals.set(productName, (preparationTotals.get(productName) || 0) + quantity);
      });
    });

    const preparationSummary = `
      <div class="order-preparation-summary" aria-label="Récapitulatif des articles à préparer">
        <div class="order-preparation-summary-heading">
          <strong>À préparer</strong>
          <span>${ordersToPrepare.length} ${ordersToPrepare.length > 1 ? 'commandes' : 'commande'} · ${preparationItemCount} ${preparationItemCount > 1 ? 'articles' : 'article'}</span>
        </div>
        ${preparationTotals.size
          ? `<ul>${[...preparationTotals.entries()]
            .sort(([nameA], [nameB]) => nameA.localeCompare(nameB))
            .map(([name, quantity]) => `<li><span>${escapeHtml(name)}</span><strong>× ${quantity}</strong></li>`)
            .join('')}</ul>`
          : '<p>Aucun article à préparer.</p>'}
      </div>`;
    const paymentToggle = (order) => `
      <button type="button"
              class="order-payment-toggle ${order.is_paid ? 'is-paid' : ''}"
              data-order-id="${order.id}"
              aria-pressed="${Boolean(order.is_paid)}">
        ${order.is_paid ? 'Payée' : 'À encaisser'}
      </button>`;

    const orderCards = activeOrders.map((order) => {
      const items = (order.items || []).map((item) =>
        `${escapeHtml(item.product_name)} × ${item.quantity}`
      ).join(' · ');
      const progress = getCurrentOrderProgress(order);
      const steps = [
        { key: 'preparing', label: 'Commandée', progress: 1 },
        { key: 'prepared', label: 'Prête', progress: 2 },
        { key: 'delivered', label: 'Récupérée', progress: 3 },
      ];

      return `
        <article class="current-order-card">
          <div class="current-order-heading">
            <div>
              <strong>${escapeHtml(order.customer_name)}</strong>
              <small>${escapeHtml(order.order_code)} · ${escapeHtml(order.payment_method || 'carte')}</small>
              <p class="current-order-items">${items || 'Détail indisponible'}</p>
            </div>
            <div class="current-order-meta">
              <strong>${formatEuros(order.total_price)}</strong>
              ${paymentToggle(order)}
              ${state.isAdmin ? `
                <button type="button"
                        class="order-cancel-toggle"
                        data-order-id="${order.id}"
                        aria-pressed="false">Annuler</button>` : ''}
            </div>
          </div>
          <ol class="current-order-timeline" aria-label="Suivi de la commande">
            ${steps.map((step) => {
              const isComplete = progress >= step.progress;
              return `
                <li class="current-order-step ${isComplete ? 'is-complete' : ''}">
                  <button type="button"
                          class="order-step-toggle"
                          data-order-id="${order.id}"
                          data-step="${step.key}"
                          aria-label="${isComplete ? 'Annuler' : 'Valider'} l’étape ${step.label}"
                          aria-pressed="${isComplete}">
                    <span aria-hidden="true">${isComplete ? '✓' : ''}</span>
                  </button>
                  <span class="current-order-step-label">${step.label}</span>
                </li>`;
            }).join('')}
          </ol>
        </article>`;
    }).join('');

    elements.adminModeViewHost.innerHTML = `
      <section class="admin-users-panel current-orders-view" aria-label="Commandes en cours">
        <div class="admin-users-panel-header">
          <h2>COMMANDES EN COURS</h2>
          <p>Suivi de la préparation et du retrait des commandes.</p>
        </div>
        <section class="current-orders-section" aria-label="Commandes à traiter">
          <h3>En cours <span>${activeOrders.length}</span></h3>
          ${preparationSummary}
          <div class="current-orders-list">
            ${orderCards || '<p class="stats-empty">Aucune commande en cours.</p>'}
          </div>
        </section>
      </section>`;
  }

  async function handleTreasuryRefillSubmit(event) {
    event.preventDefault();
    const formData = new FormData(elements.adminRefillForm);
    const refill = Object.fromEntries(formData.entries());
    refill.amount = Number(refill.amount);
    const editingRefillId = state.editingTreasuryRefillId;

    try {
      const url = editingRefillId
        ? `/api/admin/treasury/refills/${editingRefillId}`
        : '/api/admin/treasury/refills';
      const res = await authFetch(url, {
        method: editingRefillId ? 'PATCH' : 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(refill),
      });
      const data = await res.json();
      if (!res.ok) {
        showToast(data.error || 'Impossible d’enregistrer la dépense.', 'error');
        return;
      }
      closeAdminRefillModal();
      showToast(editingRefillId ? 'Dépense modifiée.' : 'Dépense enregistrée.', 'success');
      await loadAdminTreasury();
    } catch (err) {
      console.error(err);
      showToast('Erreur réseau.', 'error');
    }
  }

  async function handleProjectionDateChange(event) {
    const input = event.target.closest('.treasury-projection-date');
    if (!input) return;
    try {
      const res = await authFetch(`/api/orders/${input.dataset.orderId}`, {
        method: 'PATCH',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ projection_date: input.value }),
      });
      const data = await res.json();
      if (!res.ok) {
        showToast(data.error || 'Impossible de modifier la date.', 'error');
        return;
      }
      loadAdminTreasury();
    } catch (err) {
      console.error(err);
      showToast('Erreur réseau.', 'error');
    }
  }

  function renderAdminUsers(users) {
    if (!elements.adminUsersList) return;
    if (!users.length) {
      elements.adminUsersList.innerHTML = '<div class="stats-empty" style="padding: 1rem;">Aucun compte enregistré.</div>';
      return;
    }

    const currentUserId = state.user ? state.user.id : null;

    elements.adminUsersList.innerHTML = `
      <table class="admin-users-table">
        <thead>
          <tr>
            <th>Pseudo</th>
            <th>Rôle</th>
            <th>Inscription</th>
            <th>Actions</th>
          </tr>
        </thead>
        <tbody>
          ${users
            .map((u) => {
              const isSelf = u.id === currentUserId;
              const dateStr = u.created_at ? String(u.created_at).split(' ')[0] : '-';
              const roleBadge = u.is_admin
                ? '<span class="role-badge is-admin">Admin</span>'
                : '<span class="role-badge is-member">Membre</span>';
              const toggleLabel = u.is_admin ? 'Révoquer admin' : 'Nommer admin';

              return `
                <tr class="${isSelf ? 'is-current-user' : ''}">
                  <td><strong>${escapeHtml(u.username)}</strong></td>
                  <td>${roleBadge}</td>
                  <td style="font-family: var(--font-typewriter); font-size: 0.8rem; color: var(--text-muted);">${escapeHtml(dateStr)}</td>
                  <td>
                    <div class="admin-user-actions">
                      <button type="button"
                              class="btn-user-action btn-toggle-admin"
                              data-user-id="${u.id}"
                              data-make-admin="${u.is_admin ? '0' : '1'}"
                              ${isSelf ? 'disabled title="Impossible de modifier vos propres droits"' : ''}>
                        ${toggleLabel}
                      </button>
                      <button type="button"
                              class="btn-user-action btn-danger btn-delete-user"
                              data-user-id="${u.id}"
                              data-username="${escapeHtml(u.username)}"
                              ${isSelf ? 'disabled title="Impossible de supprimer votre propre compte"' : ''}>
                        Supprimer
                      </button>
                    </div>
                  </td>
                </tr>
              `;
            })
            .join('')}
        </tbody>
      </table>
    `;

    elements.adminUsersList.querySelectorAll('.btn-toggle-admin').forEach((btn) => {
      btn.addEventListener('click', async (e) => {
        const userId = parseInt(e.currentTarget.dataset.userId, 10);
        const makeAdmin = e.currentTarget.dataset.makeAdmin === '1';
        await handleToggleUserAdmin(userId, makeAdmin);
      });
    });

    elements.adminUsersList.querySelectorAll('.btn-delete-user').forEach((btn) => {
      btn.addEventListener('click', async (e) => {
        const userId = parseInt(e.currentTarget.dataset.userId, 10);
        const username = e.currentTarget.dataset.username;
        if (confirm(`Voulez-vous vraiment supprimer le compte « ${username} » ?`)) {
          await handleDeleteUser(userId);
        }
      });
    });
  }

  async function handleToggleUserAdmin(userId, makeAdmin) {
    try {
      const res = await authFetch(`/api/admin/users/${userId}`, {
        method: 'PATCH',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ is_admin: makeAdmin }),
      });
      const data = await res.json();
      if (!res.ok) {
        showToast(data.error || 'Erreur lors de la mise à jour des droits.', 'error');
        return;
      }
      showToast(data.message || 'Droits mis à jour.', 'success');
      loadAdminUsers();
    } catch (err) {
      console.error(err);
      showToast('Erreur réseau.', 'error');
    }
  }

  async function handleDeleteUser(userId) {
    try {
      const res = await authFetch(`/api/admin/users/${userId}`, {
        method: 'DELETE',
      });
      const data = await res.json();
      if (!res.ok) {
        showToast(data.error || 'Erreur lors de la suppression.', 'error');
        return;
      }
      showToast(data.message || 'Compte supprimé.', 'success');
      loadStats();
      loadAdminUsers();
    } catch (err) {
      console.error(err);
      showToast('Erreur réseau.', 'error');
    }
  }

  // ----------------- Entry Point -----------------

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', init);
  } else {
    init();
  }
})();
