import dashboardBg from '../assets/Dashboardbackground.jpeg';

/**
 * Fixed full-page background image with a light stone overlay.
 * Mount as the first child of a page's root element.
 * Sits behind all content (-z-10) above the body background.
 */
export default function PageBackground() {
  return (
    <div
      className="fixed inset-0 -z-10 bg-cover bg-center"
      style={{ backgroundImage: `url(${dashboardBg})` }}
    >
      <div className="absolute inset-0 bg-stone-50/50"></div>
    </div>
  );
}
