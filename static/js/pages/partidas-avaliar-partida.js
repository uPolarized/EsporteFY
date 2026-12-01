(() => {
  document.addEventListener("DOMContentLoaded", () => {
    const starGroups = document.querySelectorAll(".star-rating");

    function syncStars(group, activeValue) {
      const allLabels = group.querySelectorAll("label");
      const val = Number.parseInt(activeValue, 10);
      const hasRating = Number.isFinite(val) && val >= 1;

      group.classList.toggle("rated", hasRating);
      allLabels.forEach((lbl, idx) => {
        lbl.classList.toggle("selected", hasRating && idx < val);
      });
    }

    starGroups.forEach((group) => {
      const inputs = group.querySelectorAll('input[type="radio"]');
      const initiallyChecked = group.querySelector('input[type="radio"]:checked');
      if (initiallyChecked) {
        syncStars(group, initiallyChecked.value);
      }

      inputs.forEach((input) => {
        input.addEventListener("change", (e) => {
          syncStars(group, e.target.value);
        });

        input.addEventListener("focus", (e) => {
          const checked = group.querySelector('input[type="radio"]:checked');
          syncStars(group, checked ? checked.value : e.target.value);
        });

        input.addEventListener("blur", () => {
          const checked = group.querySelector('input[type="radio"]:checked');
          syncStars(group, checked ? checked.value : 0);
        });
      });
    });
  });
})();
