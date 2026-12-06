(function () {
  const MONTHS = [
    'Jan', 'Feb', 'Mar', 'Apr', 'Mei', 'Jun',
    'Jul', 'Agu', 'Sep', 'Okt', 'Nov', 'Des',
  ];

  window.cmMonthPicker = function (config) {
    const initial = (config && config.initial ? String(config.initial) : '').trim();
    const parts = initial.split('-');
    const nowYear = new Date().getFullYear();
    const initYear = parts.length === 2 && /^\d{4}$/.test(parts[0]) ? Number(parts[0]) : nowYear;

    return {
      open: false,
      value: /^\d{4}-\d{2}$/.test(initial) ? initial : '',
      viewYear: initYear,
      months: MONTHS,
      placeholder: (config && config.placeholder) || 'Pilih bulan',

      displayLabel() {
        if (!this.value) return this.placeholder;
        const [y, m] = this.value.split('-');
        const idx = Number(m) - 1;
        if (!y || Number.isNaN(idx) || idx < 0 || idx > 11) return this.placeholder;
        return `${MONTHS[idx]} ${y}`;
      },

      isSelected(monthIndex) {
        const mm = String(monthIndex + 1).padStart(2, '0');
        return this.value === `${this.viewYear}-${mm}`;
      },

      selectMonth(monthIndex) {
        const mm = String(monthIndex + 1).padStart(2, '0');
        this.value = `${this.viewYear}-${mm}`;
        this.open = false;
      },

      clearValue() {
        this.value = '';
        this.open = false;
      },

      prevYear() {
        if (this.viewYear > 1990) this.viewYear -= 1;
      },

      nextYear() {
        if (this.viewYear < 2100) this.viewYear += 1;
      },
    };
  };
})();
