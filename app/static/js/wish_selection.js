// -----------------------------------------------------------------
// Merking av flere ønsker på egen ønskeliste, og sletting med angre
// -----------------------------------------------------------------

const selected_wish_ids = new Set();

$(document).ready(function() {
    $("#select-wishes").on("click", function() {
        setSelecting(!$("body").hasClass("selecting-wishes"));
    });
    $("#cancel-selection").on("click", function() { setSelecting(false); });
    $("#select-all-wishes").on("click", function() {
        const $boxes = $(".wish-select");
        const check_all = $boxes.not(":checked").length > 0;
        $boxes.prop("checked", check_all).trigger("change");
    });
    $(".wishes-list").on("change", ".wish-select", function() {
        const id = Number(this.value);
        this.checked ? selected_wish_ids.add(id) : selected_wish_ids.delete(id);
        $(this).closest(".wish-item").toggleClass("wish-item--selected", this.checked);
        updateSelectionBar();
    });
    $("#move-selected").on("change", function() {
        moveWishes([...selected_wish_ids], Number(this.value), $(this).find(":selected").text());
        this.value = "";
    });
    $("#delete-selected").on("click", function() {
        deleteWishes([...selected_wish_ids]);
    });
});

function setSelecting(selecting) {
    $("body").toggleClass("selecting-wishes", selecting);
    $("#select-wishes").attr("aria-pressed", String(selecting));
    $("#selection-bar").prop("hidden", !selecting);
    $(".wish-select").prop("checked", false);
    $(".wish-item--selected").removeClass("wish-item--selected");
    selected_wish_ids.clear();
    updateSelectionBar();
}

function updateSelectionBar() {
    const count = selected_wish_ids.size;
    const total = $(".wish-select").length;
    $("#selection-count").text(count + " valgt");
    $("#select-all-wishes").text(total > 0 && count === total ? "Velg ingen" : "Velg alle");
    $("#move-selected, #delete-selected").prop("disabled", count === 0);
}

// The cards are drawn again on sorting, filtering, and resizing. Wishes that are
// no longer visible are dropped, so nobody deletes a wish they cannot see.
function restoreSelection() {
    const visible = new Set($(".wish-select").map(function() { return Number(this.value); }).get());
    selected_wish_ids.forEach(function(id) {
        if (!visible.has(id)) {
            selected_wish_ids.delete(id);
        }
    });
    $(".wish-select").each(function() {
        this.checked = selected_wish_ids.has(Number(this.value));
        $(this).closest(".wish-item").toggleClass("wish-item--selected", this.checked);
    });
    updateSelectionBar();
}

function postWishes(action, data) {
    return $.ajax({
        url: "/api/wishes/" + action,
        type: "POST",
        contentType: "application/json",
        data: JSON.stringify(data),
    }).fail(function(xhr) {
        showToast(xhr.responseJSON?.error || "Det oppstod en feil. Prøv igjen.");
    });
}

function wishCount(count) {
    return count === 1 ? "Ønsket" : count + " ønsker";
}

function deleteWishes(ids) {
    return postWishes("delete", { wish_ids: ids }).done(function() {
        setSelecting(false);
        requestWishes();
        showToast(wishCount(ids.length) + " er slettet.", {
            img: "/static/img/great-success/very-nice-great-success.jpg",
            action_text: "Angre",
            action: function() {
                postWishes("restore", { wish_ids: ids }).done(function() {
                    requestWishes();
                    showToast(wishCount(ids.length) + " er tilbake.");
                });
            },
        });
    });
}

function moveWishes(ids, list_id, list_title) {
    return postWishes("move", { wish_ids: ids, destination_list_id: list_id }).done(function() {
        setSelecting(false);
        requestWishes();
        showToast(wishCount(ids.length) + " er flyttet til «" + list_title + "».");
    });
}
