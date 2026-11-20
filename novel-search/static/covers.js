// Small foil stamps for the seven original jacket designs. All coordinates are in a 120 × 82 box.
function paintJacket(canvas, volume, color) {
  const ctx = canvas.getContext('2d');
  if (!ctx) return;
  canvas.width = 360;
  canvas.height = 246;
  ctx.scale(3, 3);
  ctx.strokeStyle = color;
  ctx.fillStyle = color;
  ctx.lineCap = 'round';
  ctx.lineJoin = 'round';

  function ink(path, width = 1.25) {
    ctx.lineWidth = width;
    ctx.stroke(new Path2D(path));
  }
  function star(x, y, radius) {
    ctx.beginPath();
    for (let i = 0; i < 8; i++) {
      const angle = Math.PI * i / 4;
      const r = i % 2 ? radius * .24 : radius;
      const px = x + r * Math.cos(angle);
      const py = y + r * Math.sin(angle);
      if (i === 0) ctx.moveTo(px, py);
      else ctx.lineTo(px, py);
    }
    ctx.closePath();
    ctx.fill();
  }

  // The same scattered printer's ornaments tie the seven bindings together.
  star(24, 27, 4); star(96, 49, 4.5); star(81, 14, 2); star(33, 63, 2.2);
  ctx.globalAlpha = .65;
  for (const [x, y] of [[19,43],[30,17],[90,28],[77,70],[41,74],[102,37]]) {
    ctx.beginPath(); ctx.arc(x, y, .95, 0, Math.PI * 2); ctx.fill();
  }
  ctx.globalAlpha = 1;
  switch (volume) {
    case 1: // Faceted stone.
      ink('M35 40 L49 23 L72 20 L85 37 L68 56 L51 63 Z M35 40 L56 42 L72 20 M49 23 L56 42 L51 63 M56 42 L85 37 M56 42 L68 56', 1.8);
      ink('M49 27 L41 38 M75 28 L80 35 M58 46 L65 54 M37 53 L31 54 M81 59 L86 63 M58 15 L56 10');
      break;
    case 2: // The serpent.
      ink('M38 63 C52 67 55 56 47 49 C29 34 49 17 66 24 C89 33 82 48 65 46 C55 45 55 37 65 37 C83 36 88 23 77 17 Q71 14 68 20 L73 24 C78 22 77 29 65 30 C45 30 45 50 62 53 C85 59 96 37 80 24 M38 63 C41 58 50 58 42 48 C26 28 51 11 70 20', 1.6);
      ink('M68 20 L61 18 L57 20 M61 18 L60 15 M70 18 L71 18 M49 29 l3 3 m0 -5 l3 3 m1 -5 l3 3 M61 48 l2 3 m2 -3 l2 3');
      break;
    case 3: // A turning hourglass.
      ink('M39 15 L80 15 L80 19 L39 19 Z M39 65 L80 65 L80 69 L39 69 Z M43 19 C43 32 50 35 57 40 C60 43 43 48 43 65 M75 19 C75 31 68 36 62 40 C59 43 75 48 75 65 M39 22 L39 62 M80 22 L80 62', 1.65);
      ink('M47 27 Q59 31 72 27 M49 30 L58 37 L67 31 M47 61 L58 51 L71 61 Z M59 45 L59 47 M43 12 L76 12');
      break;
    case 4: // Flame over a two-handled chalice.
      ink('M42 37 Q60 40 78 37 L75 47 Q72 56 62 57 L62 64 L71 68 L49 68 L58 64 L58 57 Q46 56 44 46 Z M43 40 Q29 32 33 44 Q35 50 48 51 M77 40 Q91 33 87 44 Q84 50 72 51 M43 41 Q61 44 77 41', 1.7);
      ink('M48 33 C40 21 56 23 56 10 C68 17 57 21 62 25 C65 20 73 18 70 12 C82 24 69 29 71 34 M53 32 C53 27 60 25 60 21 M65 34 L69 28');
      break;
    case 5: // Rising phoenix.
      ink('M58 51 Q48 46 41 37 Q31 24 26 13 Q42 19 51 29 Q41 15 38 10 Q55 18 60 39 Q63 29 67 28 L71 28 L76 31 L70 33 Q70 41 65 46 Q79 40 92 19 Q94 39 76 51 Q87 47 91 43 Q85 57 67 59 L59 73 L60 61 L50 70 L54 58 L44 63 Z',1.55);
      ink('M32 21 Q42 36 54 42 M40 23 Q48 36 56 39 M88 31 Q80 44 68 49 M83 45 L69 54 M53 54 L59 50 M65 32 L66 32');
      break;
    case 6: // Stoppered potion bottle.
      ink('M51 13 L68 13 L66 20 L53 20 Z M51 21 L68 21 L68 25 L64 25 L64 35 C64 39 80 45 80 56 Q80 69 60 69 Q39 69 39 56 C39 46 55 39 55 35 L55 25 L51 25 Z M42 52 Q50 49 58 52 Q66 55 77 51',1.7);
      ink('M46 51 Q42 56 46 61 M50 62 L52 63 M61 17 l2 -3 M54 16 l2 -3 M57 43 C57 41 60 41 60 43 C60 45 57 45 57 43 Z M67 59 C67 56 71 56 71 59 C71 62 67 62 67 59 Z');
      break;
    case 7: // Hallows.
      ink('M60 12 L88 63 L32 63 Z M60 12 L60 63', 1.8);
      ctx.beginPath(); ctx.arc(60, 46, 16, 0, 2*Math.PI); ctx.stroke();
      ink('M37 67 L84 67 M30 57 L54 15 M77 28 L81 35');
      break;
    default: // Uploaded books.
      ink('M32 24 Q48 19 60 28 Q72 19 88 24 L88 58 Q74 54 60 63 Q47 54 32 58 Z M60 28 L60 63 M38 32 Q47 30 54 34 M66 34 Q74 29 82 32',1.7);
  }
}
