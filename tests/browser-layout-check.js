/* Evaluate on each real-browser viewport; the driver must assert result.pass. */
(() => {
  const viewportWidth = document.documentElement.clientWidth;
  const contentWidth = document.documentElement.scrollWidth;
  return {
    url: location.href,
    viewportWidth,
    contentWidth,
    pass: contentWidth <= viewportWidth + 1,
    overflowingElements: Array.from(document.querySelectorAll('body *')).map(element => {
      const rect = element.getBoundingClientRect();
      return {tag: element.tagName, id: element.id, className: element.className, left: rect.left, right: rect.right, width: rect.width};
    }).filter(rect => rect.width > 0 && (rect.right > viewportWidth + 1 || rect.left < -1)).slice(0, 20)
  };
})()
