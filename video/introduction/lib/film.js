// The header stays put while a new query replaces the last one.
function editor() {
  return gsap.timeline({ paused: true })
}

function typeLine(tl, selector, at, duration = 0.5) {
  tl.fromTo(selector, { clipPath: "inset(0 100% 0 0)" },
    { clipPath: "inset(0 0% 0 0)", duration, ease: "power4.out" }, at)
}
