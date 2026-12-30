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
