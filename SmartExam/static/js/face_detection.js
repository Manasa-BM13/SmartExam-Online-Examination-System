(() => {
  const video = document.getElementById("webcam");
  const canvas = document.getElementById("capture");
  const start = document.getElementById("startCamera");
  const status = document.getElementById("faceStatus");
  const timer = document.getElementById("timer");
  const form = document.getElementById("examForm");
  if (!video || !start) return;

  let stream = null, monitor = null, seconds = Number(timer.dataset.minutes) * 60;
  let busy = false;

  function updateTimer() {
    const m = Math.floor(seconds / 60), s = seconds % 60;
    timer.textContent = `${String(m).padStart(2,"0")}:${String(s).padStart(2,"0")}`;
    if (seconds <= 0) { clearInterval(clock); form.requestSubmit(); return; }
    seconds--;
  }
  const clock = setInterval(updateTimer, 1000);
  updateTimer();

  start.addEventListener("click", async () => {
    try {
      stream = await navigator.mediaDevices.getUserMedia({video:{facingMode:"user"}, audio:false});
      video.srcObject = stream;
      status.textContent = "Webcam active. Face detection is running.";
      start.disabled = true;
      monitor = setInterval(sendFrame, 5000);
    } catch (e) {
      status.textContent = "Camera permission was not granted. You can still continue if your exam rules allow it.";
    }
  });

  async function sendFrame() {
    if (busy || video.readyState < 2) return;
    busy = true;
    try {
      const ctx = canvas.getContext("2d");
      canvas.width = 320; canvas.height = Math.round(320 * video.videoHeight / video.videoWidth);
      ctx.drawImage(video, 0, 0, canvas.width, canvas.height);
      const response = await fetch("/detect-face", {
        method:"POST", headers:{"Content-Type":"application/json"},
        body:JSON.stringify({attempt_id:window.SMARTEXAM_ATTEMPT_ID, image:canvas.toDataURL("image/jpeg",0.65)})
      });
      const data = await response.json();
      if (data.ok) {
        status.textContent = data.status === "one_face" ? "One face detected." :
          data.status === "no_face" ? "No face detected. Please stay in camera view." :
          "Multiple faces detected. Please ensure you are alone.";
      }
    } catch (e) { status.textContent = "Face detection temporarily unavailable."; }
    finally { busy = false; }
  }

  form.addEventListener("submit", () => {
    if (monitor) clearInterval(monitor);
    if (stream) stream.getTracks().forEach(track => track.stop());
  });
  window.addEventListener("beforeunload", () => {
    if (monitor) clearInterval(monitor);
    if (stream) stream.getTracks().forEach(track => track.stop());
  });
})();
