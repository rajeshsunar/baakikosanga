/**
 * Opening splash: logo, name and tagline, then it fades away by itself.
 *
 * Server-rendered and pure CSS, so it is on screen from the very first paint
 * (it also hides the moment while the app loads) and needs no JavaScript to
 * leave. It shows once per app session: SPLASH_SCRIPT marks <html> before the
 * first paint when it has already been shown, and the CSS then hides it.
 */

export const SPLASH_SCRIPT = `try{if(sessionStorage.getItem("bks-splash")){document.documentElement.dataset.splash="done"}else{sessionStorage.setItem("bks-splash","1")}}catch(e){}`;

export function Splash() {
  return (
    <div id="splash" aria-hidden="true">
      <div className="splash-glow" />
      {/* eslint-disable-next-line @next/next/no-img-element -- must paint before JS loads */}
      <img src="/icons/icon-512.png" alt="" width={112} height={112} className="splash-logo" />
      <p className="splash-name" lang="ne">
        <span className="text-terracotta-500">बाँकी</span>
        <span className="text-sage-500">कोसँग</span>
      </p>
      <p className="splash-tagline" lang="ne">
        हर-हिसाब को साथी
      </p>
      <div className="splash-bar">
        <span />
      </div>
    </div>
  );
}
