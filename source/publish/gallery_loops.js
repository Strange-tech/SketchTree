// A clip is fetched only when its card enters the viewport. The full-resolution
// drawing stays available for the zoom dialog and for browsers without video.
const galleryLoops = (() => {
  const gallery = $('gallery'), detail = $('detail'), toggle = $('galleryToggle');
  const reduced = matchMedia('(prefers-reduced-motion: reduce)');
  const visible = new Set();
  let enabled = !reduced.matches;

  function permitted(video) {
    return enabled && visible.has(video) && !gallery.hidden && !document.hidden && !detail.open;
  }

  function still(video) {
    if (!video.isConnected) return;
    observer?.unobserve(video);
    visible.delete(video);
    const image = photo(video.dataset.still, video.getAttribute('aria-label'));
    image.className = 'galleryPreview';
    image.dataset.still = video.dataset.still;
    video.replaceWith(image);
  }

  function sync(video) {
    video.autoplay = permitted(video);
    if (!video.autoplay) {
      video.pause();
      if (visible.has(video) && !video.hasAttribute('src') && !video.poster) {
        video.poster = video.dataset.still;
      }
      return;
    }
    if (!video.hasAttribute('src')) video.src = video.dataset.clip;
    if (!video.paused) return;
    const attempt = video.play();
    if (attempt) attempt.catch(error => {
      if (!permitted(video) || error.name === 'AbortError') return;
      if (error.name === 'NotAllowedError') {
        video.poster = video.dataset.still;
        setEnabled(false);
      } else {
        still(video);
      }
    });
  }

  function refresh() {
    visible.forEach(sync);
  }

  function setEnabled(next) {
    enabled = next;
    const action = next ? 'Pause' : 'Play';
    toggle.querySelector('span').textContent = action;
    toggle.title = action + ' gallery previews';
    toggle.setAttribute('aria-label', toggle.title);
    toggle.querySelector('path').setAttribute('d', next ? 'M4 3h4v14H4zm8 0h4v14h-4z' : 'M5 3v14l12-7z');
    refresh();
  }

  const observer = 'IntersectionObserver' in window ? new IntersectionObserver(changes => {
    for (const {target, isIntersecting} of changes) {
      if (!target.isConnected) continue;
      if (isIntersecting) visible.add(target);
      else visible.delete(target);
      sync(target);
    }
  }) : null;

  function setPreview(button, row) {
    const previous = button.querySelector('.galleryPreview');
    if (previous?.dataset.still === row.preview) return;
    if (previous) {
      if (previous.tagName === 'VIDEO') {
        observer?.unobserve(previous);
        visible.delete(previous);
        previous.pause();
        previous.removeAttribute('src');
        previous.load();
      }
      previous.remove();
    }
    const video = node('video','galleryPreview');
    video.setAttribute('aria-label', row.name + ' sketch');
    video.dataset.still = row.preview;
    video.dataset.clip = row.clip;
    video.preload = 'none';
    video.loop = video.playsInline = video.defaultMuted = video.muted = true;
    video.disablePictureInPicture = true;
    video.addEventListener('error', () => still(video), {once:true});
    button.append(video);
    if (observer) observer.observe(video);
    else {
      visible.add(video);
      sync(video);
    }
  }

  const visibility = new MutationObserver(refresh);
  visibility.observe(gallery, {attributes:true,attributeFilter:['hidden']});
  visibility.observe(detail, {attributes:true,attributeFilter:['open']});
  document.addEventListener('visibilitychange', refresh);
  window.addEventListener('pageshow', refresh);
  if (reduced.addEventListener) reduced.addEventListener('change', () => setEnabled(!reduced.matches));
  toggle.addEventListener('click', () => setEnabled(!enabled));
  setEnabled(enabled);
  return {setPreview};
})();
