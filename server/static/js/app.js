/**
 * ReFind shared frontend behaviour.
 * Uses event delegation so HTMX-swapped content keeps working.
 */
(function () {
  'use strict';

  function refreshIcons(root) {
    if (window.lucide) {
      window.lucide.createIcons({ nodes: root ? [root] : undefined });
    }
  }

  function dismissToasts() {
    document.querySelectorAll('.toast').forEach(function (toast) {
      setTimeout(function () {
        toast.classList.add('is-leaving');
        setTimeout(function () {
          toast.remove();
        }, 350);
      }, 4000);
    });
  }

  function closeProfileDropdown() {
    var dropdown = document.getElementById('profile-dropdown');
    var btn = document.getElementById('profile-btn');
    if (dropdown) dropdown.classList.remove('is-open');
    if (btn) btn.setAttribute('aria-expanded', 'false');
  }

  function closeMobileNav() {
    var drawer = document.getElementById('mobile-nav');
    var toggle = document.getElementById('mobile-nav-toggle');
    var backdrop = document.getElementById('mobile-nav-backdrop');
    if (drawer) drawer.classList.remove('is-open');
    if (backdrop) {
      backdrop.classList.remove('is-open');
      backdrop.hidden = true;
    }
    if (toggle) toggle.setAttribute('aria-expanded', 'false');
    document.body.classList.remove('nav-open');
  }

  function openMobileNav() {
    var drawer = document.getElementById('mobile-nav');
    var toggle = document.getElementById('mobile-nav-toggle');
    var backdrop = document.getElementById('mobile-nav-backdrop');
    if (drawer) drawer.classList.add('is-open');
    if (backdrop) {
      backdrop.hidden = false;
      backdrop.classList.add('is-open');
    }
    if (toggle) toggle.setAttribute('aria-expanded', 'true');
    document.body.classList.add('nav-open');
  }

  function closeMobileFilters() {
    var panel = document.getElementById('mobile-filters');
    var backdrop = document.getElementById('mobile-filters-backdrop');
    if (panel) panel.classList.remove('is-open');
    if (backdrop) {
      backdrop.classList.remove('is-open');
      backdrop.hidden = true;
    }
    document.body.classList.remove('filters-open');
  }

  function openMobileFilters() {
    var panel = document.getElementById('mobile-filters');
    var backdrop = document.getElementById('mobile-filters-backdrop');
    if (panel) panel.classList.add('is-open');
    if (backdrop) {
      backdrop.hidden = false;
      backdrop.classList.add('is-open');
    }
    document.body.classList.add('filters-open');
  }

  function syncListingTypeFields() {
    var priceField = document.getElementById('price-field');
    var wantedField = document.getElementById('wanted-field');
    if (!priceField || !wantedField) return;
    var selected = document.querySelector('input[name="listing_type"]:checked');
    var val = selected ? selected.value : 'sell';
    priceField.style.display = val === 'sell' ? '' : 'none';
    wantedField.style.display = val === 'exchange' ? 'block' : 'none';
    var donateField = document.getElementById('donate-field');
    if (donateField) donateField.style.display = val === 'donate' ? 'block' : 'none';
  }

  document.addEventListener('DOMContentLoaded', function () {
    refreshIcons();
    dismissToasts();
    syncListingTypeFields();

    var msgs = document.getElementById('thread-messages');
    if (msgs) msgs.scrollTop = msgs.scrollHeight;

    var authPage = document.querySelector('.auth-page');
    if (authPage && authPage.dataset.screen) {
      var screen = authPage.dataset.screen;
      document.querySelectorAll('.auth-screen').forEach(function (panel) {
        panel.classList.toggle('is-active', panel.dataset.panel === screen);
      });
    }
  });

  document.body.addEventListener('htmx:afterSwap', function (event) {
    refreshIcons(event.target);
  });

  document.body.addEventListener('htmx:afterSettle', function (event) {
    refreshIcons(event.target);
  });

  function getTheme() {
    return document.documentElement.getAttribute('data-theme') || 'light';
  }

  function setTheme(theme) {
    document.documentElement.setAttribute('data-theme', theme);
    try {
      localStorage.setItem('refind-theme', theme);
    } catch (e) { /* ignore */ }
    refreshIcons();
  }

  function toggleTheme() {
    setTheme(getTheme() === 'dark' ? 'light' : 'dark');
  }

  document.addEventListener('click', function (event) {
    if (event.target.closest('#theme-toggle')) {
      toggleTheme();
      return;
    }

    var profileBtn = event.target.closest('#profile-btn');
    if (profileBtn) {
      event.stopPropagation();
      var dropdown = document.getElementById('profile-dropdown');
      if (!dropdown) return;
      var open = dropdown.classList.toggle('is-open');
      profileBtn.setAttribute('aria-expanded', open ? 'true' : 'false');
      return;
    }

    if (!event.target.closest('.profile-dropdown-wrapper')) {
      closeProfileDropdown();
    }

    if (event.target.closest('#mobile-nav-toggle')) {
      var drawer = document.getElementById('mobile-nav');
      if (drawer && drawer.classList.contains('is-open')) {
        closeMobileNav();
      } else {
        openMobileNav();
      }
      return;
    }

    if (event.target.closest('[data-close-mobile-nav], #mobile-nav-backdrop')) {
      closeMobileNav();
      return;
    }

    if (event.target.closest('#mobile-filters-toggle')) {
      openMobileFilters();
      return;
    }

    if (event.target.closest('[data-close-mobile-filters], #mobile-filters-backdrop')) {
      closeMobileFilters();
    }
  });

  document.addEventListener('keydown', function (event) {
    if (event.key === 'Escape') {
      closeProfileDropdown();
      closeMobileNav();
      closeMobileFilters();
    }
  });

  // Listing form helpers (price / exchange fields + image preview)
  document.addEventListener('change', function (event) {
    if (event.target.matches('input[name="listing_type"]')) {
      syncListingTypeFields();
    }

    if (event.target.matches('input[type="file"][accept^="image"]')) {
      var input = event.target;
      var file = input.files && input.files[0];
      var slot = input.closest('.image-upload-slot, .form-field');
      var errorEl = slot ? slot.querySelector('.client-error') : null;
      if (!file) return;
      var allowed = ['image/jpeg', 'image/png', 'image/webp'];
      var problem = '';
      if (allowed.indexOf(file.type) === -1) problem = 'Only JPG, PNG and WebP images are allowed.';
      else if (file.size > 5 * 1024 * 1024) problem = 'Images must be 5 MB or smaller.';
      if (errorEl) { errorEl.textContent = problem; errorEl.hidden = !problem; }
      if (problem) { input.value = ''; if (!errorEl) showToast(problem, 'error'); return; }
      var label = slot ? slot.querySelector('.image-upload-label') : null;
      if (!label) return;
      label.innerHTML = '';
      var img = document.createElement('img');
      img.className = 'img-preview';
      img.alt = 'Preview of selected photo';
      img.src = URL.createObjectURL(file);
      label.appendChild(img);
    }
  });

  // Auth screen toggles + password visibility
  document.addEventListener('click', function (event) {
    var go = event.target.closest('[data-go]');
    if (go) {
      var authPage = document.querySelector('.auth-page');
      if (!authPage) return;
      var screen = go.dataset.go;
      authPage.dataset.screen = screen;
      document.querySelectorAll('.auth-screen').forEach(function (panel) {
        panel.classList.toggle('is-active', panel.dataset.panel === screen);
      });
      window.history.replaceState({}, '', window.location.pathname + '?screen=' + screen);
      refreshIcons();
      return;
    }

    var toggle = event.target.closest('.password-toggle');
    if (toggle) {
      var input = toggle.closest('.auth-input').querySelector('input');
      if (input) input.type = input.type === 'password' ? 'text' : 'password';
    }
  });

  // Product gallery (thumbnails + previous/next)
  function thumbs() { return Array.prototype.slice.call(document.querySelectorAll('.thumb-btn')); }
  function showGalleryIndex(index) {
    var all = thumbs();
    if (!all.length) return;
    index = (index + all.length) % all.length;
    var main = document.getElementById('main-img');
    if (main) main.src = all[index].dataset.full;
    all.forEach(function (b, i) { b.classList.toggle('active', i === index); });
  }
  document.addEventListener('click', function (event) {
    var thumb = event.target.closest('.thumb-btn');
    if (thumb) { showGalleryIndex(thumbs().indexOf(thumb)); return; }
    var step = event.target.closest('[data-gallery-step]');
    if (step) {
      var current = thumbs().findIndex(function (b) { return b.classList.contains('active'); });
      showGalleryIndex(current + parseInt(step.dataset.galleryStep, 10));
    }
  });

  // Confirmation prompts for destructive actions
  document.addEventListener('click', function (event) {
    var btn = event.target.closest('[data-confirm]');
    if (btn && !window.confirm(btn.dataset.confirm)) {
      event.preventDefault();
      event.stopImmediatePropagation();
    }
  }, true);

  // Loading state on regular (non-HTMX) form submits
  document.addEventListener('submit', function (event) {
    var form = event.target;
    if (form.hasAttribute('hx-post') || form.hasAttribute('hx-get')) return;
    var btn = form.querySelector('button[type="submit"][data-loading-text]');
    if (btn) setTimeout(function () { btn.disabled = true; btn.textContent = btn.dataset.loadingText; }, 0);
  });

  // Messaging: Enter to send, keep the thread scrolled to the newest message
  document.addEventListener('keydown', function (event) {
    if (event.key === 'Enter' && !event.shiftKey && event.target.matches('#message-form textarea')) {
      event.preventDefault();
      var form = event.target.form;
      if (event.target.value.trim()) { if (form.requestSubmit) form.requestSubmit(); else form.submit(); }
    }
  });
  var threadPinned = true;
  document.addEventListener('scroll', function (event) {
    var el = event.target;
    if (el && el.id === 'thread-messages') threadPinned = el.scrollHeight - el.scrollTop - el.clientHeight < 80;
  }, true);

  // HTMX integration: progress bar, error toasts, scroll handling
  document.addEventListener('htmx:beforeRequest', function () { document.body.classList.add('htmx-loading'); });
  document.addEventListener('htmx:afterRequest', function (event) {
    document.body.classList.remove('htmx-loading');
    var xhr = event.detail.xhr;
    if (event.detail.failed && xhr && xhr.status && xhr.status !== 204) {
      showToast('Something went wrong (' + xhr.status + '). Please try again.', 'error');
    }
  });
  document.addEventListener('htmx:sendError', function () {
    document.body.classList.remove('htmx-loading');
    showToast('Network error: your change was not saved. Check your connection and retry.', 'error');
  });
  document.addEventListener('htmx:afterSwap', function (event) {
    if (event.target.id === 'thread-messages' && (threadPinned || event.detail.requestConfig.verb === 'post')) {
      event.target.scrollTop = event.target.scrollHeight;
    }
  });

  function showToast(text, kind) {
    var host = document.getElementById('toast-host');
    if (!host) return;
    var stack = host.querySelector('.toast-stack');
    if (!stack) {
      stack = document.createElement('div');
      stack.className = 'toast-stack';
      stack.setAttribute('aria-live', 'polite');
      host.appendChild(stack);
    }
    var toast = document.createElement('div');
    toast.className = 'toast ' + (kind || 'success');
    toast.setAttribute('role', 'alert');
    toast.textContent = text;
    stack.appendChild(toast);
    setTimeout(function () { toast.classList.add('is-leaving'); setTimeout(function () { toast.remove(); }, 350); }, 4000);
  }

  // Horizontal scrollers (category chips, home sections): hidden scrollbar,
  // prev/next buttons on pointer devices, edge fades showing more content.
  function enhanceScrollers(root) {
    (root || document).querySelectorAll('.category-quick, .section-scroller').forEach(function (row) {
      if (row.parentElement.classList.contains('scroll-shell')) return;
      var shell = document.createElement('div');
      shell.className = 'scroll-shell' + (row.classList.contains('section-scroller') ? ' is-section' : '');
      row.parentNode.insertBefore(shell, row);
      shell.appendChild(row);
      ['prev', 'next'].forEach(function (dir) {
        var btn = document.createElement('button');
        btn.type = 'button';
        btn.className = 'scroll-btn ' + dir;
        btn.setAttribute('aria-label', dir === 'prev' ? 'Scroll left' : 'Scroll right');
        btn.innerHTML = '<i data-lucide="chevron-' + (dir === 'prev' ? 'left' : 'right') + '"></i>';
        btn.addEventListener('click', function () {
          row.scrollBy({ left: (dir === 'prev' ? -1 : 1) * Math.max(row.clientWidth * 0.85, 200), behavior: 'smooth' });
        });
        shell.appendChild(btn);
      });
      var update = function () {
        var max = row.scrollWidth - row.clientWidth;
        shell.classList.toggle('can-left', row.scrollLeft > 4);
        shell.classList.toggle('can-right', row.scrollLeft < max - 4);
      };
      row.addEventListener('scroll', update, { passive: true });
      if (window.ResizeObserver) new ResizeObserver(update).observe(row);
      // Keep the active category chip in view.
      var active = row.querySelector('.cat-link.active');
      if (active && active.offsetLeft > row.clientWidth - 60) row.scrollLeft = active.offsetLeft - 40;
      update();
      refreshIcons(shell);
    });
  }

  // Header gains a soft shadow once the page scrolls.
  function updateHeaderShadow() {
    var header = document.querySelector('.site-header');
    if (header) header.classList.toggle('is-scrolled', window.scrollY > 8);
  }
  window.addEventListener('scroll', updateHeaderShadow, { passive: true });
  document.addEventListener('DOMContentLoaded', function () { enhanceScrollers(); updateHeaderShadow(); });
  document.addEventListener('htmx:afterSettle', function (event) { enhanceScrollers(event.target); });
  window.refindToast = showToast;
  // Pause order-status polling while the user is typing inside it.
  window.refindStatusIdle = function () {
    var a = document.activeElement;
    return !(a && a.closest && a.closest('#request-status'));
  };
})();
