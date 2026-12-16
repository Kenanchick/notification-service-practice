const form = document.querySelector("#notification");
const channel = document.querySelector("#channel");
const recipient = document.querySelector("#recipient");
const subjectField = document.querySelector("#subject-field");
const subject = document.querySelector("#subject");
const message = document.querySelector("#message");
const attachment = document.querySelector("#attachment");
const hint = document.querySelector("#message-hint");
const button = document.querySelector("#send-button");
const recipients = { [channel.value]: recipient.value };
let activeChannel = channel.value;

function updateMessageLimit() {
  const hasAttachment = attachment.files.length > 0;
  const limit = hasAttachment ? 1024 : 4096;
  const count = Array.from(message.value.trim()).length;
  hint.hidden = channel.value !== "telegram";
  hint.textContent = `${count} / ${limit} символов`;
  message.setCustomValidity(!hint.hidden && count > limit ? `Сократите текст до ${limit} символов.` : "");
}

function updateChannel() {
  const telegram = channel.value === "telegram";
  if (activeChannel !== channel.value) {
    recipients[activeChannel] = recipient.value;
    activeChannel = channel.value;
    recipient.value = recipients[activeChannel] || "";
  }
  recipient.type = telegram ? "text" : "email";
  recipient.placeholder = telegram ? "Chat ID или @имя канала" : "name@example.com";
  subjectField.hidden = telegram;
  subject.disabled = telegram;
  subject.required = !telegram;
  updateMessageLimit();
}

channel.addEventListener("change", updateChannel);
message.addEventListener("input", updateMessageLimit);
attachment.addEventListener("change", () => {
  const file = attachment.files[0];
  const tooLarge = file && file.size > 8 * 1024 * 1024;
  attachment.setCustomValidity(tooLarge ? "Файл должен быть не больше 8 МБ." : "");
  updateMessageLimit();
});
form.addEventListener("submit", () => {
  button.disabled = true;
  button.textContent = "Отправляем…";
});
window.addEventListener("pageshow", () => {
  button.disabled = false;
  button.textContent = "Отправить";
  updateChannel();
});
updateChannel();
