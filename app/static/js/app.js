document.addEventListener("DOMContentLoaded", () => {
  const expiryRadios = document.querySelectorAll('input[name="expiry_kind"]');
  const expiryDate = document.getElementById("expiry-date-field");
  const remindDays = document.getElementById("remind-days-field");
  const reminderEnabled = document.getElementById("reminder-enabled-field");

  function updateExpiryFields() {
    if (!expiryRadios.length) return;
    const selected = document.querySelector('input[name="expiry_kind"]:checked')?.value;
    const showDate = selected === "dated";
    if (expiryDate) expiryDate.hidden = !showDate;
    if (remindDays) remindDays.hidden = !showDate;
    if (reminderEnabled) reminderEnabled.hidden = !showDate;
    const dateInput = expiryDate?.querySelector("input");
    if (dateInput) dateInput.required = showDate;
  }

  expiryRadios.forEach((radio) => radio.addEventListener("change", updateExpiryFields));
  updateExpiryFields();

  document.querySelectorAll("form[data-auto-upload]").forEach((form) => {
    const input = form.querySelector('input[type="file"]');
    const picker = form.querySelector(".file-picker");
    const label = form.querySelector("[data-upload-label]");
    const status = form.querySelector("[data-upload-status]");
    if (!input) return;

    input.addEventListener("change", () => {
      const file = input.files && input.files[0];
      if (!file || form.dataset.uploading === "true") return;

      form.dataset.uploading = "true";
      form.setAttribute("aria-busy", "true");
      if (picker) {
        picker.classList.add("is-uploading");
        picker.setAttribute("aria-disabled", "true");
      }
      if (label) label.textContent = "正在上传…";
      if (status) status.textContent = "已选择 " + file.name + "，正在上传…";

      if (typeof form.requestSubmit === "function") {
        form.requestSubmit();
      } else {
        form.submit();
      }
    });
  });
  document.querySelectorAll("form[data-confirm]").forEach((form) => {
    form.addEventListener("submit", (event) => {
      if (!window.confirm(form.dataset.confirm)) event.preventDefault();
    });
  });

  document.querySelectorAll("button[data-confirm]").forEach((button) => {
    button.addEventListener("click", (event) => {
      if (!window.confirm(button.dataset.confirm)) event.preventDefault();
    });
  });

  document.querySelectorAll("a[data-confirm]").forEach((link) => {
    link.addEventListener("click", (event) => {
      if (!window.confirm(link.dataset.confirm)) event.preventDefault();
    });
  });

  document.querySelectorAll("[data-category-manage-toggle]").forEach((button) => {
    const list = document.getElementById(button.getAttribute("aria-controls"));
    const label = button.querySelector("[data-category-manage-label]");
    if (!list || !label) return;

    button.addEventListener("click", () => {
      const managing = !list.classList.contains("is-managing");
      list.classList.toggle("is-managing", managing);
      button.setAttribute("aria-expanded", String(managing));
      label.textContent = managing ? "完成管理" : "管理分类";
      if (!managing) list.querySelectorAll(".category-delete[open]").forEach((item) => { item.open = false; });
    });
  });

  document.querySelectorAll(".flash-close").forEach((button) => {
    button.addEventListener("click", () => button.closest(".flash")?.remove());
  });
});
