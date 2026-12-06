(function () {
  window.cmImageCropper = function (config) {
    const aspectRatio = Number(config.aspectRatio || 1);
    const outputWidth = Number(config.outputWidth || 512);
    const outputHeight = Number(config.outputHeight || Math.round(outputWidth / aspectRatio));
    const inputId = config.inputId;

    return {
      hasImage: false,
      previewUrl: config.initialUrl || '',
      srcUrl: '',
      imgEl: null,
      naturalW: 0,
      naturalH: 0,
      stageW: 280,
      stageH: Math.round(280 / aspectRatio),
      zoom: 1,
      offsetX: 0,
      offsetY: 0,
      dragging: false,
      startX: 0,
      startY: 0,
      startOffsetX: 0,
      startOffsetY: 0,
      errorMsg: '',
      croppedReady: false,

      init() {
        this.$nextTick(() => this.measureStage());
      },

      measureStage() {
        const el = this.$refs.stage;
        if (!el) return;
        const rect = el.getBoundingClientRect();
        if (rect.width > 0) {
          this.stageW = rect.width;
          this.stageH = rect.height || rect.width / aspectRatio;
        }
      },

      onFileSelect(event) {
        const file = event.target.files && event.target.files[0];
        if (!file) return;
        if (!/^image\/(jpeg|png|webp)$/i.test(file.type)) {
          this.errorMsg = 'Format gambar harus JPG, PNG, atau WebP.';
          return;
        }
        if (file.size > 8 * 1024 * 1024) {
          this.errorMsg = 'Ukuran gambar maksimal 8 MB.';
          return;
        }
        this.errorMsg = '';
        if (this.srcUrl) URL.revokeObjectURL(this.srcUrl);
        this.srcUrl = URL.createObjectURL(file);
        const img = new Image();
        img.onload = () => {
          this.imgEl = img;
          this.naturalW = img.naturalWidth;
          this.naturalH = img.naturalHeight;
          this.hasImage = true;
          this.zoom = 1;
          this.offsetX = 0;
          this.offsetY = 0;
          this.croppedReady = false;
          this.$nextTick(() => {
            this.measureStage();
            this.clampOffsets();
            this.applyCrop();
          });
        };
        img.onerror = () => {
          this.errorMsg = 'Berkas gambar tidak dapat dibaca.';
        };
        img.src = this.srcUrl;
      },

      baseScale() {
        if (!this.naturalW || !this.naturalH) return 1;
        return Math.max(this.stageW / this.naturalW, this.stageH / this.naturalH);
      },

      clampOffsets() {
        const scale = this.baseScale() * this.zoom;
        const dispW = this.naturalW * scale;
        const dispH = this.naturalH * scale;
        const maxX = Math.max(0, (dispW - this.stageW) / 2);
        const maxY = Math.max(0, (dispH - this.stageH) / 2);
        this.offsetX = Math.max(-maxX, Math.min(maxX, this.offsetX));
        this.offsetY = Math.max(-maxY, Math.min(maxY, this.offsetY));
      },

      imageStyle() {
        if (!this.naturalW || !this.naturalH) return '';
        const scale = this.baseScale() * this.zoom;
        const w = this.naturalW * scale;
        const h = this.naturalH * scale;
        const left = (this.stageW - w) / 2 + this.offsetX;
        const top = (this.stageH - h) / 2 + this.offsetY;
        return `width:${w}px;height:${h}px;left:${left}px;top:${top}px;`;
      },

      startDrag(e) {
        if (!this.hasImage) return;
        this.dragging = true;
        this.startX = e.clientX;
        this.startY = e.clientY;
        this.startOffsetX = this.offsetX;
        this.startOffsetY = this.offsetY;
        if (e.target && e.target.setPointerCapture) {
          e.target.setPointerCapture(e.pointerId);
        }
      },

      onDrag(e) {
        if (!this.dragging) return;
        this.offsetX = this.startOffsetX + (e.clientX - this.startX);
        this.offsetY = this.startOffsetY + (e.clientY - this.startY);
        this.clampOffsets();
      },

      endDrag() {
        if (!this.dragging) return;
        this.dragging = false;
        this.applyCrop();
      },

      onZoomChange() {
        this.clampOffsets();
        this.applyCrop();
      },

      onWheel(e) {
        if (!this.hasImage) return;
        e.preventDefault();
        const delta = e.deltaY < 0 ? 0.1 : -0.1;
        this.zoom = Math.max(1, Math.min(3, Number((this.zoom + delta).toFixed(2))));
        this.onZoomChange();
      },

      applyCrop(onDone) {
        if (!this.imgEl || !this.stageW || !this.stageH) return;
        this.measureStage();
        const scale = this.baseScale() * this.zoom;
        const dispW = this.naturalW * scale;
        const dispH = this.naturalH * scale;
        const left = (this.stageW - dispW) / 2 + this.offsetX;
        const top = (this.stageH - dispH) / 2 + this.offsetY;

        const sx = Math.max(0, -left / scale);
        const sy = Math.max(0, -top / scale);
        const sw = Math.min(this.naturalW - sx, this.stageW / scale);
        const sh = Math.min(this.naturalH - sy, this.stageH / scale);

        const canvas = document.createElement('canvas');
        canvas.width = outputWidth;
        canvas.height = outputHeight;
        const ctx = canvas.getContext('2d');
        ctx.fillStyle = '#FFFFFF';
        ctx.fillRect(0, 0, outputWidth, outputHeight);
        ctx.drawImage(this.imgEl, sx, sy, sw, sh, 0, 0, outputWidth, outputHeight);

        const writeBlob = (blob, ext) => {
          if (!blob) return;
          const fileInput = document.getElementById(inputId);
          if (fileInput && typeof DataTransfer !== 'undefined') {
            const dt = new DataTransfer();
            dt.items.add(new File([blob], `cropped.${ext}`, { type: blob.type }));
            fileInput.files = dt.files;
          }
          const nextUrl = URL.createObjectURL(blob);
          const prevUrl = this.previewUrl;
          this.previewUrl = nextUrl;
          this.croppedReady = true;
          if (prevUrl && prevUrl.startsWith('blob:')) {
            URL.revokeObjectURL(prevUrl);
          }
          if (typeof onDone === 'function') {
            onDone(nextUrl);
          }
        };

        canvas.toBlob(
          (blob) => {
            if (blob && blob.type === 'image/webp') {
              writeBlob(blob, 'webp');
            } else {
              canvas.toBlob((jpg) => writeBlob(jpg, 'jpg'), 'image/jpeg', 0.85);
            }
          },
          'image/webp',
          0.82
        );
      },
    };
  };
})();
