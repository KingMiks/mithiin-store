const master = document.getElementById("select-all")

master.addEventListener("change", function() {
    const boxes = document.querySelectorAll('input[name="product_ids"]');
    boxes.forEach(function (box) {
        box.checked = master.checked;
    });
});