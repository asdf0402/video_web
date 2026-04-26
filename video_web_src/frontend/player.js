const video = document.getElementById('player-video');
const screen = document.querySelector('.screen');
const btnPlay = document.getElementById('btn-play');
const btnMute = document.getElementById('btn-mute');
const btnFullscreen = document.getElementById('btn-fullscreen');
const volumeSlider = document.getElementById('volume-slider');
const progressFilled = document.querySelector('.progress-filled');
const progressThumb = document.querySelector('.progress-thumb');
const progressBar = document.querySelector('.progress-bar');
const timeCurrent = document.getElementById('time-current');
const timeTotal = document.getElementById('time-total');

const iconPlay = `<svg viewBox="0 0 24 24" fill="currentColor"><path d="M8 5v14l11-7z"/></svg>`;
const iconPause = `<svg viewBox="0 0 24 24" fill="currentColor"><path d="M6 19h4V5H6v14zm8-14v14h4V5h-4z"/></svg>`;

function formatTime(sec) {
    const m = Math.floor(sec / 60);
    const s = Math.floor(sec % 60).toString().padStart(2, '0');
    return `${m}:${s}`;
}

function updateProgress() {
    if (!video.duration) return;
    const pct = (video.currentTime / video.duration) * 100;
    progressFilled.style.width = pct + '%';
    progressThumb.style.left = pct + '%';
    timeCurrent.textContent = formatTime(video.currentTime);
}

video.addEventListener('loadedmetadata', () => {
    timeTotal.textContent = formatTime(video.duration);
});

video.addEventListener('timeupdate', updateProgress);

video.addEventListener('play', () => {
    btnPlay.innerHTML = iconPause;
    screen.classList.remove('paused');
});

video.addEventListener('pause', () => {
    btnPlay.innerHTML = iconPlay;
    screen.classList.add('paused');
});

video.addEventListener('ended', () => {
    btnPlay.innerHTML = iconPlay;
    screen.classList.add('paused');
});

btnPlay.addEventListener('click', () => {
    video.paused ? video.play() : video.pause();
});

screen.addEventListener('click', (e) => {
    if (e.target.closest('.progress-bar') || e.target.closest('.controls-row')) return;
    video.paused ? video.play() : video.pause();
});

btnMute.addEventListener('click', () => {
    video.muted = !video.muted;
    btnMute.querySelector('.icon-vol-on').style.display = video.muted ? 'none' : '';
    btnMute.querySelector('.icon-vol-off').style.display = video.muted ? '' : 'none';
    volumeSlider.value = video.muted ? 0 : video.volume;
});

volumeSlider.addEventListener('input', () => {
    video.volume = volumeSlider.value;
    video.muted = volumeSlider.value == 0;
    btnMute.querySelector('.icon-vol-on').style.display = video.muted ? 'none' : '';
    btnMute.querySelector('.icon-vol-off').style.display = video.muted ? '' : 'none';
});

progressBar.addEventListener('click', (e) => {
    const rect = progressBar.getBoundingClientRect();
    const ratio = (e.clientX - rect.left) / rect.width;
    video.currentTime = ratio * video.duration;
});

btnFullscreen.addEventListener('click', () => {
    if (!document.fullscreenElement) {
        screen.requestFullscreen();
    } else {
        document.exitFullscreen();
    }
});

document.addEventListener('fullscreenchange', () => {
    const isFs = !!document.fullscreenElement;
    btnFullscreen.querySelector('.icon-fs-enter').style.display = isFs ? 'none' : '';
    btnFullscreen.querySelector('.icon-fs-exit').style.display = isFs ? '' : 'none';
});

screen.classList.add('paused');
