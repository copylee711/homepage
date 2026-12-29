(() => {
  const root = document.documentElement;
  root.classList.add('js');
  // 与 index.html 一致，跨域偏好优先。挂载后由 useTheme 负责同步。
  let theme;
  try { theme = document.cookie.match(/(?:^|;\s*)copylee_theme=(dark|light|system)(?:;|$)/)?.[1]; } catch {}
  try { theme ||= localStorage.getItem('theme'); } catch {}
  if (theme !== 'light' && theme !== 'dark') {
    theme = matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light';
  }
  root.dataset.theme = theme;
  document.querySelector('meta[name="theme-color"]')?.setAttribute('content', theme === 'dark' ? '#0c0d10' : '#fcfcfd');
})();
