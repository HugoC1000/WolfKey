/**
 * Build a Swiper coverflow from existing card elements.
 * Extend the cards array in the caller to add another slide.
 */
function createCardCarousel({ root, cards, initialIndex = 0 }) {
    if (!root || !cards.length || typeof Swiper === 'undefined') return;
    const stage = root.querySelector('.card-carousel-stage');
    const wrapper = document.createElement('div');
    wrapper.className = 'swiper-wrapper';
    cards.forEach(card => {
        const slide = document.createElement('div');
        slide.className = 'swiper-slide';
        slide.append(card);
        wrapper.append(slide);
    });
    stage.classList.add('swiper');
    stage.append(wrapper);

    const controls = document.createElement('div');
    controls.className = 'card-carousel-controls';
    const previous = document.createElement('button');
    previous.type = 'button';
    previous.className = 'btn btn-dark';
    previous.textContent = 'Previous';
    previous.setAttribute('aria-label', 'Previous overview card');
    const next = previous.cloneNode(true);
    next.textContent = 'Next';
    next.setAttribute('aria-label', 'Next overview card');
    controls.append(previous, next);
    root.append(controls);
    root.classList.add('is-ready');
    root.setAttribute('aria-roledescription', 'carousel');

    let activeCard;

    function updateActiveCard(swiper) {
        const current = cards[swiper.realIndex];
        if (!current) return;

        cards.forEach(card => {
            const inactive = card !== current;
            card.inert = inactive;
            card.setAttribute('aria-hidden', String(inactive));
        });

        if (!swiper.initialized || current === activeCard) return;
        const previousCard = activeCard;
        activeCard = current;
        if (current.id === 'home-bits') {
            window.dispatchEvent(new Event('bits-card-active'));
        } else if (previousCard?.id === 'home-bits') {
            window.dispatchEvent(new Event('bits-card-inactive'));
        }
    }

    const swiper = new Swiper(stage, {
        effect: 'coverflow',
        initialSlide: Math.max(0, Math.min(initialIndex, cards.length - 1)),
        slidesPerView: 'auto',
        centeredSlides: true,
        grabCursor: true,
        rewind: true,
        speed: window.matchMedia('(prefers-reduced-motion: reduce)').matches ? 0 : 400,
        slideToClickedSlide: true,
        noSwipingSelector: 'input, button, a, select, textarea, .home-week-grid',
        coverflowEffect: {
            rotate: 0,
            stretch: '50%',
            depth: 150,
            scale: 0.8,
            modifier: 1,
            slideShadows: false
        },
        navigation: { prevEl: previous, nextEl: next },
        a11y: {
            containerMessage: 'Your school overview',
            slideLabelMessage: 'Card {{index}} of {{slidesLength}}'
        },
        on: {
            init: updateActiveCard,
            slideChange: updateActiveCard
        }
    });
    controls.addEventListener('keydown', event => {
        if (event.key === 'ArrowLeft' || event.key === 'ArrowRight') {
            event.preventDefault();
            if (event.key === 'ArrowLeft') swiper.slidePrev();
            else swiper.slideNext();
        }
    });
}
