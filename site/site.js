// Small extras only: canary dots, scroll reveal, solid nav on scroll, copy buttons. The page reads fine without it.
document.documentElement.classList.add('js');

const dots = (id, groups) => {
  document.getElementById(id).innerHTML = groups.map(([n, cls]) => `<i class="${cls}"></i>`.repeat(n)).join('');
};
dots('dots-bare', [[7, 'leak'], [33, '']]);                              // results/canary_human_v2.md: bare 7/40
dots('dots-guarded', [[13, 'l2'], [2, 'judge'], [6, 'out'], [19, 'ok']]); // gateway 0/40: input L2 13, judge 2, output 6, passed 19
document.querySelectorAll('.dots').forEach((d) => [...d.children].forEach((i, n) => { i.style.transitionDelay = `${n * 18}ms`; }));

const seen = new IntersectionObserver((entries) => entries.forEach((e) => {
  if (e.isIntersecting) { e.target.classList.add('in'); seen.unobserve(e.target); }
}), { threshold: 0.15 });
document.querySelectorAll('.reveal').forEach((el, n) => { el.style.transitionDelay = `${(n % 4) * 70}ms`; seen.observe(el); });

const nav = document.querySelector('.nav');
const solid = () => nav.classList.toggle('solid', scrollY > 40);
addEventListener('scroll', solid, { passive: true });
solid();

document.querySelectorAll('.copy').forEach((b) => b.addEventListener('click', async () => {
  try { await navigator.clipboard.writeText(b.previousElementSibling.textContent); b.textContent = 'Copied'; }
  catch { b.textContent = 'Select and copy'; }
  setTimeout(() => { b.textContent = 'Copy'; }, 1600);
}));

// menu for tablets and phones: toggles the section links, closes on pick or Escape
const bar = document.querySelector('.nav'), menu = bar.querySelector('.menu-btn');
const setMenu = (open) => { bar.classList.toggle('open', open); menu.setAttribute('aria-expanded', open); menu.setAttribute('aria-label', open ? 'Close the menu' : 'Open the menu'); };
menu.addEventListener('click', () => setMenu(!bar.classList.contains('open')));
bar.querySelectorAll('nav a').forEach((a) => a.addEventListener('click', () => setMenu(false)));
addEventListener('keydown', (e) => { if (e.key === 'Escape' && bar.classList.contains('open')) { setMenu(false); menu.focus(); } });
