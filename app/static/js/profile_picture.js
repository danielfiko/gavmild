// Choose, crop, and remove the profile picture on the dashboard.
$(document).ready(function() {
    const OUTPUT_SIZE = 640;
    const $current = $("#picture-current");
    const $form = $("#picture-form");
    const $error = $("#picture-error");
    const input = $form.find("input[type=file]")[0];
    const preview = document.getElementById("picture-preview");
    let cropper = null;

    function closeCropper() {
        if (cropper) {
            cropper.destroy();
            cropper = null;
        }
        if (preview.src) {
            URL.revokeObjectURL(preview.src);
            preview.removeAttribute("src");
        }
        input.value = "";
        $form.prop("hidden", true);
        $current.show();
    }

    function showError(message) {
        closeCropper();
        $error.text(message);
    }

    $("#picture-choose").on("click", function() { input.click(); });
    $("#picture-cancel").on("click", closeCropper);

    $(input).on("change", function() {
        if (!input.files.length) {
            return;
        }
        $error.text("");
        preview.onload = function() {
            // Cropper loads the image again itself, so only the first load counts
            preview.onload = null;
            $current.hide();
            $form.prop("hidden", false);
            cropper = new Cropper(preview, {
                aspectRatio: 1,
                viewMode: 3,
                dragMode: "move",
                autoCropArea: 1,
                cropBoxMovable: false,
                cropBoxResizable: false,
                toggleDragModeOnDblclick: false,
                guides: false,
                center: false,
                highlight: false,
            });
        };
        preview.onerror = function() {
            showError("Vi kunne ikke åpne bildet. Prøv et bilde i JPG- eller PNG-format.");
        };
        preview.src = URL.createObjectURL(input.files[0]);
    });

    $form.on("click", "[data-zoom]", function() {
        cropper.zoom($(this).data("zoom"));
    });

    // Send only the part inside the frame, not the original photo
    $form.on("submit", function(event) {
        event.preventDefault();
        const canvas = cropper && cropper.getCroppedCanvas({
            width: OUTPUT_SIZE,
            height: OUTPUT_SIZE,
            fillColor: "#fff",
            imageSmoothingQuality: "high",
        });
        if (!canvas) {
            showError("Vi kunne ikke lese bildet. Prøv et annet bilde.");
            return;
        }
        $("#picture-submit").prop("disabled", true);
        canvas.toBlob(function(blob) {
            const files = new DataTransfer();
            files.items.add(new File([blob], "profilbilde.jpg", { type: "image/jpeg" }));
            input.files = files.files;
            // The submit button is named "submit" and hides the form's own method
            HTMLFormElement.prototype.submit.call($form[0]);
        }, "image/jpeg", 0.9);
    });

    $("#picture-remove-form").on("submit", function(event) {
        event.preventDefault();
        const form = this;
        showAlertModal({
            title: "Fjerne profilbildet?",
            message: "Da vises forbokstaven din i stedet.",
            confirm_text: "Fjern bildet",
            danger: true,
            send_callback: function() { form.submit(); },
        });
    });
});
