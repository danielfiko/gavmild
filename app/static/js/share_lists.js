// -----------------------------------------------------------------
// Deling av egne lister med folk uten konto
// -----------------------------------------------------------------

$(document).ready(function() {
    $("#share-lists").on("click", function() {
        loadModal("/api/lists/share-modal").then(function() {
            $(".share-lists li").each(function() {
                showShareLink($(this), $(this).find(".share-url").data("path"));
            });
        });
    });
    $(document)
        .on("click", ".share-turn-on", function() { changeSharing($(this).closest("li"), "POST"); })
        .on("click", ".share-confirm-off", function() { changeSharing($(this).closest("li"), "DELETE"); })
        .on("click", ".share-turn-off", function() { showSharePart($(this).closest("li"), ".share-confirm"); })
        .on("click", ".share-cancel-off", function() { showSharePart($(this).closest("li"), ".share-on"); })
        .on("click", ".share-copy", function() { copyShareLink($(this).closest("li").find(".share-url")[0]); });
});

function showSharePart($item, part) {
    $item.find(".share-off, .share-on, .share-confirm").prop("hidden", true);
    $item.find(part).prop("hidden", false);
}

function showShareLink($item, path) {
    const url = path ? window.location.origin + path : "";
    $item.find(".share-url").val(url);
    $item.find(".share-open").attr("href", url);
    showSharePart($item, path ? ".share-on" : ".share-off");
}

function changeSharing($item, method) {
    $.ajax({ url: "/api/lists/" + $item.data("list-id") + "/share", type: method })
        .done(function(response) { showShareLink($item, response.path); })
        .fail(function(xhr) {
            showToast(xhr.responseJSON?.error || "Det oppstod en feil. Prøv igjen.");
        });
}

async function copyShareLink(input) {
    input.select();
    try {
        await navigator.clipboard.writeText(input.value);
        showToast("Lenken er kopiert.");
    } catch (error) {
        showToast("Lenken er merket. Kopier den selv.");
    }
}
