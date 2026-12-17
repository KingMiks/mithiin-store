document.querySelectorAll(".range-pair").forEach(function (pair) {
  const minSlider = pair.querySelector(".range-min");
  const maxSlider = pair.querySelector(".range-max");
  const minBox = document.querySelector('input[name="' + pair.dataset.minBox + '"]');
  const maxBox = document.querySelector('input[name="' + pair.dataset.maxBox + '"]');

  function raiseMin() {
  if (Number(minSlider.value) >= Number(minSlider.max) / 2) {
    minSlider.style.zIndex = "2";
  } else {
    minSlider.style.zIndex = "";
  }
}

  // On load: put the sliders where the boxes say (if the boxes have values)
  if (minBox.value) { minSlider.value = minBox.value; }
  if (maxBox.value) { maxSlider.value = maxBox.value; }
  raiseMin();

  // Dragging a slider fills its box
  minSlider.addEventListener("input", function () {
    if (Number(minSlider.value) > Number(maxSlider.value)) {
      minSlider.value = maxSlider.value;   // the min handle can't pass the max
    }
    minBox.value = minSlider.value;
    raiseMin();
  });

  maxSlider.addEventListener("input", function () {
    // ___ the mirror image: the max handle can't go below the min
    if (Number(maxSlider.value) < Number(minSlider.value)){
      maxSlider.value = minSlider.value;
    }
    maxBox.value = maxSlider.value;
    
  });

  // Typing in a box moves its slider
  minBox.addEventListener("input", function () { minSlider.value = minBox.value; raiseMin();});
  maxBox.addEventListener("input", function () { maxSlider.value = maxBox.value; });
});