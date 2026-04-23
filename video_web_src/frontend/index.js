const DUMMY_VIDEOS = Array.from({ length: 50 }, (_, i) => ({
    id: i + 1,
    title: `영상 제목 ${i + 1}`,
    channel: `채널 ${(i % 5) + 1}`,
    thumbnail: "",
}));

const PAGE_SIZE = 10;
let currentPage = 1;
let isLoading = false;

const grid = document.querySelector('#video-grid');

function createCard(video) {
    const card = document.createElement('div');
    card.className = 'video_card';
    card.innerHTML = `
        <figure class="thumbnail">
            <img src="${video.thumbnail}" alt="${video.title}">
            <figcaption>${video.title}</figcaption>
        </figure>
    `;
    return card;
}

function loadMore() {
    if (isLoading) return;
    const start = (currentPage - 1) * PAGE_SIZE;
    const items = DUMMY_VIDEOS.slice(start, start + PAGE_SIZE);
    if (items.length === 0) return;

    isLoading = true;
    items.forEach(v => grid.appendChild(createCard(v)));
    currentPage++;
    isLoading = false;
}

const observer = new IntersectionObserver((entries) => {
    if (entries[0].isIntersecting) loadMore();
});

observer.observe(document.querySelector('#scroll-end'));

document.querySelector('#search-bar').addEventListener('keydown', (e) => {
    if (e.key === 'Enter') {

    }
});

document.querySelector('.nav-hot-algorithm').addEventListener('click', (e) => {

});

loadMore();
