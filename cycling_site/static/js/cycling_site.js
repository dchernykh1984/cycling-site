(function () {
    // The reader's own time zone, for the times the server writes into the pages that follow (issue
    // #344). Here rather than in base.html, so a skin with its own copy of base.html keeps it. An IANA
    // name is cookie-safe as it is; the server would not decode a percent-encoded one.
    try {
        var zone = Intl.DateTimeFormat().resolvedOptions().timeZone;
        var stored = document.cookie.match(/(?:^|; )tz=([^;]*)/);
        if (zone && (!stored || stored[1] !== zone)) {
            document.cookie = 'tz=' + zone + ';path=/;max-age=31536000;samesite=lax';
        }
    } catch (e) { /* no Intl: the site's default zone stands */ }

    // A language button sends the page as it is now. The calendar and the map keep the period and the
    // filters picked on them in the page (window.currentViewUrl), not in the address they were opened
    // at -- which was all the button sent, so switching language there dropped both.
    document.addEventListener('submit', function (event) {
        var form = event.target;
        var next = form.querySelector('input[name="next"]');
        if (!window.currentViewUrl || !next || !/set_language\/$/.test(form.getAttribute('action') || '')) return;
        next.value = window.currentViewUrl();
    });

    // The skin chooser (_skin_select.html), in the navbar and on the profile.
    function saveSkin(key) {
        if (document.body.dataset.authenticated !== 'true') {
            // A cookie, not the browser's storage: the server draws the page in the guest's skin.
            document.cookie = 'skin=' + key + ';path=/;max-age=31536000;samesite=lax';
            return Promise.resolve();
        }
        var csrf = (document.cookie.match(/csrftoken=([^;]+)/) || [])[1] || '';
        // From the template: the address carries the reader's language prefix, and the bare one
        // answers a POST with a redirect that drops the request body.
        return fetch(document.body.dataset.themeUrl, {
            method: 'POST',
            headers: {'Content-Type': 'application/json', 'X-CSRFToken': csrf},
            body: JSON.stringify({theme: key})
        });
    }

    document.addEventListener('click', function (event) {
        // The menu's items, and the button of a skin on offer (_skin_offer.html).
        var item = event.target.closest('.skin-select [data-skin-key], .skin-offer [data-skin-key]');
        if (!item) return;
        var key = item.dataset.skinKey, mode = item.dataset.mode;
        var saved = saveSkin(key);
        if (item.dataset.reload) {
            // A skin of its own is coming or going: its stylesheet, script and templates with it.
            saved.then(function () { location.reload(); });
            return;
        }
        document.documentElement.setAttribute('data-skin', key);
        document.documentElement.setAttribute('data-bs-theme', mode);
        showSkin(key, mode);
    });

    // Every chooser on the page (navbar, profile) shows the skin the page is in.
    function showSkin(key, mode) {
        document.querySelectorAll('.skin-select').forEach(function (chooser) {
            chooser.querySelector('.skin-icon').innerHTML = mode === 'dark' ? '&#9790;' : '&#9728;';
            chooser.querySelectorAll('[data-skin-key]').forEach(function (item) {
                var on = item.dataset.skinKey === key;
                item.classList.toggle('active', on);
                if (on) item.setAttribute('aria-current', 'true'); else item.removeAttribute('aria-current');
                var name = chooser.querySelector('.skin-name');
                if (on && name) name.textContent = item.textContent;
            });
        });
    }

    // The server drew the choosers for the skin it knew of; on a guest's first visit after the
    // switch to the cookie, the early script in base.html has since moved the page to their old one.
    document.addEventListener('DOMContentLoaded', function () {
        var root = document.documentElement;
        showSkin(root.getAttribute('data-skin'), root.getAttribute('data-bs-theme'));
    });

    // Mark current section's nav-link as active based on the URL path
    document.addEventListener('DOMContentLoaded', function () {
        var currentPath = window.location.pathname;
        document.querySelectorAll('.navbar-nav .nav-link').forEach(function (link) {
            // The calendar's link leads to the tab last open, its filters with it: the section is the calendar whole.
            var href = (link.getAttribute('href') || '').split('?')[0].replace(/(\/calendar\/)(list|map)\/$/, '$1');
            if (href && href !== '/' && href !== '#' && currentPath.startsWith(href)) {
                link.classList.add('active');
                link.setAttribute('aria-current', 'page');
            }
        });
    });

    // The sticky category band on the participant list has to stop below the navbar, which is
    // itself sticky. Its height is not a constant: at the narrowest widths the brand wraps to a
    // second line and it grows from 88px to 128px, which would leave the band hidden behind it.
    // Measuring is the only honest way; the CSS carries a fallback for when this never runs.
    function syncStickyOffset() {
        var nav = document.querySelector('nav.navbar');
        if (!nav) {
            return;
        }
        var height = Math.round(nav.getBoundingClientRect().height);
        document.documentElement.style.setProperty('--ubt-sticky-top', height + 'px');
    }

    // Only the participant list has a band to offset, so no other page pays for the listeners.
    if (document.querySelector('.participant-category')) {
        syncStickyOffset();
        // Again once the document is parsed (in case this script ever moves above the navbar)
        // and once the web font has landed, since that is what changes the brand's line count.
        document.addEventListener('DOMContentLoaded', syncStickyOffset);
        window.addEventListener('load', syncStickyOffset);
        window.addEventListener('resize', syncStickyOffset);
        window.addEventListener('orientationchange', syncStickyOffset);
    }
}());

// Share buttons (issues #327, #613). A button may carry the text to share in data-share-text (an
// event's lines for a chat, its link inside, made by the server: calendar_app/share.py). Else a page
// may pass the address in data-share-url (an event's invitation link, say) or define
// window.shareUrl() to build it from what is on screen (the calendar's filters); otherwise the
// page's own address is shared. One rule for every button, so that alike buttons behave alike (the
// maintainer, 2026-12-07): a touch screen -- a phone, a tablet -- opens its share sheet, a text as
// the text alone so the message arrives as the site wrote it; a computer copies the text or the
// link, even where its browser has a share sheet, and so does a touch screen without one; the
// button then says so for a moment.
(function () {
    // A button's moment of saying it copied: its word at rest, as the first click of the moment found
    // it, and the timer that brings it back -- a second click inside the moment starts it again
    // rather than taking the copied word for the button's own.
    var moments = new WeakMap();
    document.addEventListener('click', function (e) {
        var btn = e.target.closest && e.target.closest('.share-btn');
        if (!btn) return;
        var text = btn.dataset.shareText;
        var url = btn.dataset.shareUrl || (window.shareUrl ? window.shareUrl() : window.location.href);
        var title = btn.dataset.shareTitle || document.title;
        var touchScreen = window.matchMedia && window.matchMedia('(pointer: coarse)').matches;
        if (navigator.share && touchScreen) {
            navigator.share(text ? { text: text } : { title: title, url: url })
                .catch(function () { /* closed by the reader */ });
            return;
        }
        if (!navigator.clipboard) return;
        navigator.clipboard.writeText(text || url).then(function () {
            var label = btn.querySelector('.share-label');
            if (!label) return;
            var moment = moments.get(btn);
            if (moment) {
                clearTimeout(moment.timer);
            } else {
                moment = { idle: label.textContent, hidden: label.classList.contains('d-none') };
                moments.set(btn, moment);
            }
            label.textContent = btn.dataset.copiedLabel;
            // A narrow screen shows the icon alone; the confirmation must show there too, or a phone
            // without a share sheet copies without a word.
            label.classList.remove('d-none');
            moment.timer = setTimeout(function () {
                label.textContent = moment.idle;
                if (moment.hidden) label.classList.add('d-none');
                moments.delete(btn);
            }, 2000);
        });
    });
}());

(function () {
    // Two downloads at a time, only near the viewport. Leave web threads free for people's marks.
    // A 503 means the server is busy with other people's previews: wait longer each time, with a
    // random spread so waiting pages do not come back together, and keep the card's place.
    var MAX_RETRIES = 12;
    var queue = [], active = 0, observer = null;
    function pump() {
        while (active < 2 && queue.length) {
            load(queue.shift());
        }
    }
    function frameOf(image) {
        return image.closest('[data-photo-preview]');
    }
    function unavailable(image) {
        var frame = frameOf(image);
        frame.querySelector('[data-photo-placeholder]').hidden = true;
        frame.querySelector('[data-photo-unavailable]').hidden = false;
    }
    function enqueue(image) {
        if (observer) {
            observer.observe(frameOf(image));  // queued again when it is, or comes back, into view
        } else {
            queue.push(image);
            pump();
        }
    }
    function retry(image, seconds) {
        image.retries = (image.retries || 0) + 1;
        if (image.retries > MAX_RETRIES) {
            unavailable(image);
            return;
        }
        // Never sooner than the server asked: a throttled storage counts every early call.
        var delay = Math.max(seconds, Math.min(seconds * Math.pow(2, image.retries - 1), 30) * (0.5 + Math.random()));
        setTimeout(function () { enqueue(image); }, delay * 1000);
    }
    function load(image) {
        active += 1;
        var controller = new AbortController();
        var timer = setTimeout(function () { controller.abort(); }, 10000);
        fetch(image.dataset.photoSrc, {signal: controller.signal}).then(function (response) {
            if (response.status === 503) {
                retry(image, Math.min(Number(response.headers.get('Retry-After')) || 2, 60));
                return null;
            }
            if (!response.ok) {
                throw new Error('preview unavailable');
            }
            return response.blob();
        }, function () {
            // Timed out or the connection dropped: the server may still finish and keep the preview.
            retry(image, 2);
            return null;
        }).then(function (blob) {
            if (!blob) return;
            var url = URL.createObjectURL(blob);
            image.onload = function () {
                URL.revokeObjectURL(url);
                image.hidden = false;
                frameOf(image).querySelector('[data-photo-placeholder]').hidden = true;
            };
            image.onerror = function () { URL.revokeObjectURL(url); unavailable(image); };
            image.src = url;
        }).catch(function () { unavailable(image); }).finally(function () {
            clearTimeout(timer);
            active -= 1;
            pump();
        });
    }
    var images = document.querySelectorAll('img[data-photo-src]');
    if (!images.length) return;
    images.forEach(function (image) {
        var placeholder = frameOf(image).querySelector('[data-photo-placeholder]');
        placeholder.textContent = placeholder.dataset.loadingLabel;
    });
    if ('IntersectionObserver' in window) {
        observer = new IntersectionObserver(function (entries) {
            entries.forEach(function (entry) {
                if (!entry.isIntersecting) return;
                observer.unobserve(entry.target);
                queue.push(entry.target.querySelector('img[data-photo-src]'));
            });
            pump();
        }, {rootMargin: '200px'});
    }
    images.forEach(enqueue);
}());

(function () {
    // How people are counted (issue #184): the page tells the site it was opened -- no cookie, nothing
    // kept about the reader but sums. A robot seldom runs scripts, which is what tells the two apart
    // (stats/middleware.py counts robots). A page that answered with an error is no page read, and one
    // Chrome drew ahead of a click it expected counts once it is shown.
    if (!navigator.sendBeacon) return;
    var navigation = performance.getEntriesByType && performance.getEntriesByType('navigation')[0];
    if (navigation && navigation.responseStatus >= 400) return;
    function count() {
        var hit = JSON.stringify({path: location.pathname, referrer: document.referrer});
        navigator.sendBeacon('/api/v1/stats/hit', new Blob([hit], {type: 'application/json'}));
    }
    if (document.prerendering) {
        document.addEventListener('prerenderingchange', count, {once: true});
    } else {
        count();
    }
}());

(function () {
    // The sticky menu's height as it is drawn, for the page's scroll padding (cycling_site.css, html):
    // an anchor scrolled to stops below the menu, not behind it, in every skin and language.
    var menu = document.querySelector('nav.navbar.sticky-top');
    if (!menu) return;
    var root = document.documentElement;
    function measure() {
        root.style.setProperty('--sticky-menu-height', menu.getBoundingClientRect().height + 'px');
    }
    measure();
    if (window.ResizeObserver) new ResizeObserver(measure).observe(menu);
    else window.addEventListener('resize', measure);
    // A page opened at an anchor was scrolled to it before the height was known: once more, now it is
    if (location.hash.length > 1) {
        var target = null;
        try { target = document.getElementById(decodeURIComponent(location.hash.slice(1))); } catch (e) { /* a bad escape */ }
        if (target) target.scrollIntoView();
    }
}());

(function () {
    // A date typed as DD.MM.YYYY (_typed_date.html, cycling_site/typed_date.py). The dots come as the digits are
    // typed; the calendar on the button beside the field opens on the date typed and writes the date picked back;
    // a date the page cannot read is named under the field when the reader leaves it, and the form waits for it.
    // window.typedDateIso(field) gives a field's date as YYYY-MM-DD, '' while it holds none.
    function read(text) {
        var s = (text || '').trim(), m, y, mo, d;
        if ((m = /^(\d{4})-(\d{1,2})-(\d{1,2})$/.exec(s))) { y = +m[1]; mo = +m[2]; d = +m[3]; }
        else if ((m = /^(\d{1,2})\s*[.\/,\- ]\s*(\d{1,2})\s*[.\/,\- ]\s*(\d{4})$/.exec(s))) { d = +m[1]; mo = +m[2]; y = +m[3]; }
        else return null;
        var date = new Date(Date.UTC(y, mo - 1, d));
        if (date.getUTCFullYear() !== y || date.getUTCMonth() !== mo - 1 || date.getUTCDate() !== d) return null;
        return {y: y, m: mo, d: d};
    }
    function pad(n, k) { n = String(n); while (n.length < k) n = '0' + n; return n; }
    function iso(date) { return pad(date.y, 4) + '-' + pad(date.m, 2) + '-' + pad(date.d, 2); }
    function typed(date) { return pad(date.d, 2) + '.' + pad(date.m, 2) + '.' + pad(date.y, 4); }
    window.typedDateIso = function (field) { var date = read(field.value); return date ? iso(date) : ''; };

    function parts(field) {
        var box = field.closest('[data-typed-date]');
        return box && {box: box, calendar: box.querySelector('.typed-date-pick input[type="date"]'),
                       error: box.nextElementSibling && box.nextElementSibling.classList.contains('typed-date-error') ? box.nextElementSibling : null};
    }
    function fieldOf(box) { return box.querySelector('input[type="text"]'); }
    // What the field holds: '' empty, else a reason it cannot be taken; the server's own message under the field
    // (data-error-for) gives way to this one
    function check(field) {
        var p = parts(field), text = field.value.trim(), date = read(text), why = '';
        if (text && !date) why = p.box.dataset.msgFormat;
        else if (date && ((p.calendar.min && iso(date) < p.calendar.min) || (p.calendar.max && iso(date) > p.calendar.max))) why = p.box.dataset.msgRange;
        if (date) field.value = typed(date);
        var form = field.form, theirs = form && form.querySelectorAll('[data-error-for="' + field.name + '"]');
        if (theirs && (why || date)) Array.prototype.forEach.call(theirs, function (el) { el.hidden = true; });
        field.classList.toggle('is-invalid', !!why);
        if (why) field.setAttribute('aria-invalid', 'true'); else field.removeAttribute('aria-invalid');
        if (p.error) {
            p.error.textContent = why;
            p.error.hidden = !why;
            var ids = (field.getAttribute('aria-describedby') || '').split(' ').filter(function (id) { return id && id !== p.error.id; });
            if (why && p.error.id) ids.push(p.error.id);
            if (ids.length) field.setAttribute('aria-describedby', ids.join(' ')); else field.removeAttribute('aria-describedby');
        }
        return why;
    }

    document.addEventListener('input', function (event) {
        var field = event.target;
        if (!field.matches || !field.matches('[data-typed-date] input[type="text"]')) return;
        // typing on at the end: the dot after the day and after the month comes by itself, and a second one is dropped
        var atEnd = field.selectionStart === field.value.length;
        if (atEnd && event.inputType === 'insertText') {
            field.value = field.value.replace(/\.{2,}/g, '.');
            if (/^\d{2}$/.test(field.value) || /^\d{1,2}\.\d{2}$/.test(field.value)) field.value += '.';
        }
        // a date put right while typing: its old reason goes at once, a new one waits until the reader leaves
        if (field.getAttribute('aria-invalid') === 'true' && read(field.value)) check(field);
    });
    document.addEventListener('change', function (event) {
        var el = event.target;
        if (!el.matches) return;
        if (el.matches('[data-typed-date] input[type="text"]')) { check(el); return; }
        if (!el.matches('.typed-date-pick input[type="date"]') || !el.value) return;
        // the date picked in the calendar goes into the field, as if typed
        var field = fieldOf(el.closest('[data-typed-date]')), m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(el.value);
        if (!field || !m) return;
        field.value = m[3] + '.' + m[2] + '.' + m[1];
        check(field);
        field.dispatchEvent(new Event('input', {bubbles: true}));
    });
    // The calendar opens on the date in the field; a phone's tap reaches the date input itself, which lies over
    // the button, and a mouse or the keyboard the button
    function open(calendar) {
        var field = fieldOf(calendar.closest('[data-typed-date]'));
        calendar.value = field ? window.typedDateIso(field) : '';
        try { if (calendar.showPicker) calendar.showPicker(); } catch (e) { /* this browser opens it from the tap itself */ }
    }
    document.addEventListener('click', function (event) {
        var pick = event.target.closest && event.target.closest('.typed-date-pick');
        if (!pick) return;
        var calendar = pick.querySelector('input[type="date"]');
        if (event.target === calendar) { calendar.value = window.typedDateIso(fieldOf(pick.closest('[data-typed-date]'))); return; }
        event.preventDefault();
        open(calendar);
    });
    document.addEventListener('pointerdown', function (event) {
        // the value is set before the browser's own tap opens the calendar on it
        var calendar = event.target.matches && event.target.matches('.typed-date-pick input[type="date"]') ? event.target : null;
        if (calendar) open(calendar);
    }, true);
    // a form waits for its dates: the first it cannot take gets the focus and its reason. A date out of sight -- a
    // person's folded away or not ticked on the page for several -- is the server's to check: it cannot be put right
    // where it cannot be seen, and it must not hold back the people who are sent.
    document.addEventListener('submit', function (event) {
        var shown = Array.prototype.filter.call(event.target.querySelectorAll('[data-typed-date] input[type="text"]'),
            function (field) { return !field.disabled && field.offsetParent !== null; });
        var bad = shown.filter(check);
        if (!bad.length) return;
        event.preventDefault();
        bad[0].focus();
    }, true);
}());
