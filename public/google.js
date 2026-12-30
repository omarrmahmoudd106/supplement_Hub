"use strict";
const form = document.getElementById("google-signin");
const googleClient = document.createElement("script");
googleClient.src = "https://accounts.google.com/gsi/client";
googleClient.async = true;
googleClient.onload = () => {
  google.accounts.id.initialize({
    client_id: form.dataset.client,
    nonce: form.dataset.nonce,
    callback: ({ credential }) => {
      form.elements.credential.value = credential;
      form.requestSubmit();
    },
  });
  google.accounts.id.renderButton(document.getElementById("google-btn"), {
    theme: "outline", size: "large", text: "continue_with",
    width: Math.min(400, Math.floor(form.clientWidth)),
  });
};
googleClient.onerror = () => {
  document.getElementById("google-btn").textContent = "Google sign-in is unavailable. Try another method.";
};
document.head.append(googleClient);
