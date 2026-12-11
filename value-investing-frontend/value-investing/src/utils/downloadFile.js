/**
 * Download a file from an authenticated endpoint and save it in the browser.
 *
 * @param {import("axios").AxiosInstance} axiosInstance authenticated axios instance
 * @param {string} url endpoint relative to REACT_APP_BASE_URL
 * @param {object} options { params, fallbackFilename }
 */
export async function downloadFile(axiosInstance, url, { params, fallbackFilename } = {}) {
  let response;
  try {
    response = await axiosInstance.get(url, { params, responseType: "blob" });
  } catch (error) {
    // With responseType "blob" the error body is a Blob too - unwrap it for a readable message.
    const data = error?.response?.data;
    if (data instanceof Blob) {
      const text = await data.text();
      let detail = text;
      try {
        detail = JSON.parse(text).detail ?? text;
      } catch (_) {
        /* not JSON */
      }
      throw new Error(detail || error.message);
    }
    throw error;
  }

  const filename =
    parseFilename(response.headers["content-disposition"]) ?? fallbackFilename ?? "download";

  const objectUrl = URL.createObjectURL(response.data);
  const link = document.createElement("a");
  link.href = objectUrl;
  link.download = filename;
  document.body.appendChild(link);
  link.click();
  link.remove();
  URL.revokeObjectURL(objectUrl);
}

function parseFilename(header) {
  if (!header) return null;
  // RFC 5987 form (used for non-ASCII names): filename*=utf-8''<percent-encoded>
  const star = /filename\*=(?:utf-8|UTF-8)''([^;]+)/.exec(header);
  if (star) return decodeURIComponent(star[1]);
  const plain = /filename="?([^";]+)"?/.exec(header);
  return plain ? plain[1] : null;
}
