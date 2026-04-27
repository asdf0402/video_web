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
const commentInput = document.querySelector('.comment-input input');

let lastVolume = 1;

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
    if (video.muted) {
        video.muted = false;
        video.volume = lastVolume;
        volumeSlider.value = lastVolume;
    } else {
        lastVolume = video.volume || 1;
        video.muted = true;
        volumeSlider.value = 0;
    }
    btnMute.querySelector('.icon-vol-on').style.display = video.muted ? 'none' : '';
    btnMute.querySelector('.icon-vol-off').style.display = video.muted ? '' : 'none';
});

volumeSlider.addEventListener('input', () => {
    video.volume = volumeSlider.value;
    video.muted = volumeSlider.value == 0;
    btnMute.querySelector('.icon-vol-on').style.display = video.muted ? 'none' : '';
    btnMute.querySelector('.icon-vol-off').style.display = video.muted ? '' : 'none';
});

let isScrubbing = false;

function seekFromEvent(e) {
    if (!video.duration) return;
    const rect = progressBar.getBoundingClientRect();
    const ratio = Math.min(1, Math.max(0, (e.clientX - rect.left) / rect.width));
    video.currentTime = ratio * video.duration;
}

progressBar.addEventListener('mousedown', (e) => {
    isScrubbing = true;
    seekFromEvent(e);
});

document.addEventListener('mousemove', (e) => {
    if (isScrubbing) seekFromEvent(e);
});

document.addEventListener('mouseup', () => {
    isScrubbing = false;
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

commentInput.addEventListener('keydown', (e) => {
    if (e.key === 'Enter') {
        console.log(commentInput.value);
        commentInput.value = '';
    }
});

screen.classList.add('paused');
