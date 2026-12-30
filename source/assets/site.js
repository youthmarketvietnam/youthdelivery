/* No API requests, storage, analytics or form submissions. */
(function () {
    'use strict';
    const toggle = document.getElementById('menuToggle');
    const nav = document.getElementById('navbarNav');
    if (toggle && nav) {
        const setMenu = function (expanded) {
            toggle.setAttribute('aria-expanded', String(expanded));
            nav.classList.toggle('menu-open', expanded);
        };
        toggle.hidden = false;
        setMenu(false);
        toggle.addEventListener('click', function () {
            setMenu(toggle.getAttribute('aria-expanded') !== 'true');
        });
        document.querySelectorAll('#navbarNav a').forEach(function (link) {
            link.addEventListener('click', function () { setMenu(false); });
        });
        document.addEventListener('keydown', function (event) {
            if (event.key === 'Escape' && toggle.getAttribute('aria-expanded') === 'true') {
                setMenu(false);
                toggle.focus();
            }
        });
        document.documentElement.classList.add('js-enabled');
    }

    const banner = document.getElementById('mainBanner');
    const gallery = document.getElementById('bannerSlides');
    const bannerControls = document.getElementById('bannerControls');
    if (banner && gallery && bannerControls && gallery.children.length > 1) {
        const slides = Array.from(gallery.children);
        const previous = document.getElementById('bannerPrevious');
        const next = document.getElementById('bannerNext');
        const playback = document.getElementById('bannerPlayback');
        const position = document.getElementById('bannerPosition');
        const reducedMotion = window.matchMedia('(prefers-reduced-motion: reduce)');
        let playing = !reducedMotion.matches;
        let hovering = false;
        let interval = null;
        let current = -1;
        let target = null;

        function updatePosition() {
            if (!gallery.clientWidth) return;
            const index = Math.min(slides.length - 1, Math.max(0, Math.round(gallery.scrollLeft / gallery.clientWidth)));
            if (target === index) target = null;
            if (index === current) return;
            current = index;
            position.textContent = (current + 1) + ' / ' + slides.length;
            slides.forEach(function (slide, slideIndex) { slide.inert = slideIndex !== current; });
        }

        function move(step) {
            const requested = (target ?? Math.max(0, current)) + step;
            const index = (requested + slides.length) % slides.length;
            target = index;
            gallery.scrollTo({
                left: index * gallery.clientWidth,
                behavior: reducedMotion.matches || requested !== index ? 'auto' : 'smooth'
            });
        }

        function restartTimer() {
            if (interval !== null) window.clearInterval(interval);
            interval = playing && !hovering && !document.hidden
                ? window.setInterval(function () { move(1); }, 5000)
                : null;
        }

        function setPlaying(value) {
            playing = value;
            playback.setAttribute('aria-label', playing ? playback.dataset.pauseLabel : playback.dataset.playLabel);
            playback.firstElementChild.textContent = playing ? 'Ⅱ' : '▶';
            position.setAttribute('aria-live', playing ? 'off' : 'polite');
            restartTimer();
        }

        function manualMove(step) {
            setPlaying(false);
            move(step);
        }

        gallery.addEventListener('scroll', updatePosition, { passive: true });
        gallery.addEventListener('pointerdown', function () {
            target = null;
            setPlaying(false);
        }, { passive: true });
        gallery.addEventListener('wheel', function (event) {
            if (!event.deltaX && !event.shiftKey) return;
            target = null;
            setPlaying(false);
        }, { passive: true });
        previous.addEventListener('click', function () { manualMove(-1); });
        next.addEventListener('click', function () { manualMove(1); });
        playback.addEventListener('click', function () { setPlaying(!playing); });
        banner.addEventListener('keydown', function (event) {
            if (event.key !== 'ArrowLeft' && event.key !== 'ArrowRight') return;
            event.preventDefault();
            manualMove(event.key === 'ArrowLeft' ? -1 : 1);
        });
        banner.addEventListener('focusin', function (event) {
            if (event.target !== playback) setPlaying(false);
        });
        banner.addEventListener('pointerenter', function (event) {
            if (event.pointerType !== 'mouse') return;
            hovering = true;
            restartTimer();
        });
        banner.addEventListener('pointerleave', function (event) {
            if (event.pointerType !== 'mouse') return;
            hovering = false;
            restartTimer();
        });
        document.addEventListener('visibilitychange', restartTimer);
        reducedMotion.addEventListener('change', function () {
            if (reducedMotion.matches) setPlaying(false);
        });
        window.addEventListener('resize', function () {
            const index = target ?? Math.max(0, current);
            target = null;
            gallery.scrollTo({ left: index * gallery.clientWidth, behavior: 'auto' });
            updatePosition();
        });
        gallery.classList.add('banner-enhanced');
        bannerControls.hidden = false;
        updatePosition();
        setPlaying(playing);
    }

    const search = document.getElementById('storeSearch');
    const control = document.getElementById('storeSearchControl');
    const noResults = document.getElementById('storeNoResults');
    const cards = Array.from(document.querySelectorAll('.store-card'));
    const normalize = function (value) {
        return String(value || '').normalize('NFD').replace(/[\u0300-\u036f]/g, '').replace(/[đĐ]/g, 'd').toLowerCase().trim();
    };
    if (search && control) {
        control.hidden = false;
        search.addEventListener('input', function () {
            const query = normalize(search.value);
            let visible = 0;
            cards.forEach(function (card) {
                card.hidden = !normalize(card.dataset.name).includes(query) && !normalize(card.dataset.address).includes(query);
                if (!card.hidden) visible += 1;
            });
            if (noResults) noResults.hidden = visible !== 0;
        });
    }
    const map = document.getElementById('main_map');
    const mapLink = document.getElementById('mapSearchLink');
    cards.forEach(function (card) {
        card.addEventListener('click', function (event) {
            if (!map || event.button !== 0 || event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
            event.preventDefault();
            map.src = card.dataset.embed;
            if (mapLink) mapLink.href = card.href;
            cards.forEach(function (other) {
                const active = other === card;
                other.classList.toggle('active', active);
                other.setAttribute('aria-current', String(active));
            });
        });
    });
}());
