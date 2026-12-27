// -----------------------------------------------------------------
// Funksjoner som brukes på sider som viser ønsker
// -----------------------------------------------------------------

let user_wishes;
$(document).ready(function() {
    // Restore order_by from localStorage before the initial fetch.
    var savedOrderBy = localStorage.getItem('orderBy');
    if (savedOrderBy) {
        $('#order_by').val(savedOrderBy);
    }

    // With hidden claims, a missing wish would reveal that it is claimed.
    // So the two choices are never on at the same time.
    setOnlyAvailable(
        localStorage.getItem('onlyAvailable') === 'true' &&
        localStorage.getItem('hideClaimed') !== 'true'
    );
    $('#only-available').on('click', function() {
        setOnlyAvailable(!only_available);
        if (only_available) {
            setHideClaimed(false);
        }
        requestWishes();
    });

    if ($('.wishes-list').length) {
        requestWishes();
    }
    // Event listener to handle back button and restore modal state
    $(window).on('popstate', function () {
        checkPathAndLoadWishModal();
    });

    $("#order_by").on("change", function() {
        localStorage.setItem('orderBy', $(this).val());
        requestWishes();
    });

    // Restore hide-claimed-icons toggle from localStorage
    setHideClaimed(localStorage.getItem('hideClaimed') === 'true');
    $('#toggle-claimed-icons').on('click', function() {
        setHideClaimed(!$('body').hasClass('hide-claimed-icons'));
        if ($('body').hasClass('hide-claimed-icons') && localStorage.getItem('onlyAvailable') === 'true') {
            setOnlyAvailable(false);
            requestWishes();
        }
    });

    // If the archived lists section exists on the page (own wish list page only),
    // fetch and render the user's archived lists on load.
    if ($('#archived-lists-section').length) {
        loadArchivedSection();
    }

    var lastWindowWidth = $(window).width();
    var resizeTimer;
    $(window).resize(function(){
        clearTimeout(resizeTimer);
        resizeTimer = setTimeout(function(){
            var currentWidth = $(window).width();
            if (currentWidth !== lastWindowWidth) {
                lastWindowWidth = currentWidth;
                showFilteredWishes();
            }
        }, 150);
    });

    checkPathAndLoadWishModal();
});

function setHideClaimed(hide) {
    localStorage.setItem('hideClaimed', hide);
    $('body').toggleClass('hide-claimed-icons', hide);
    $('#toggle-claimed-icons i').toggleClass('fa-eye', !hide).toggleClass('fa-eye-slash', hide);
}

let only_available = false;

// The choice is remembered across pages, but only used on pages with the button.
function setOnlyAvailable(only) {
    localStorage.setItem('onlyAvailable', only);
    only_available = only && $('#only-available').length > 0;
    $('#only-available').attr('aria-pressed', String(only_available));
}

function checkPathAndLoadWishModal() {
    const wish_id = getWishIdFromPath();
    if (wish_id) {
        const newPath = window.location.pathname.replace(/\/wish\/\d+/, '');
        loadModal("/api/wish/" + wish_id);
    }
    else {
        closeModal();
    }
}

function getWishIdFromPath() {
    const match = location.pathname.match(/\/wish\/(\d+)$/);
    return match ? parseInt(match[1], 10) : null;
}

function requestWishes() {
    ajaxCallCsrf("/api/wish/" + $("#filter").val(), {
        csrf_token: $("#csrf_token").val(),
        order_by: $("#content-header select").val(),
        only_available: only_available
    }).then(function(wishes) {
        user_wishes = wishes;
        if (!Object.keys(wishes).length) {
            $(".wishes-list").html(only_available ? "<h2>Ingen ledige ønsker</h2>" : "<h2>Ingen ønsker</h2>");
        }
        else {
            showFilteredWishes();
        }
    });
}

// Recalculate the number of columns based on viewport width, then render.
// Accepts a specific wishes array so filtered subsets can be displayed
// without overwriting the full user_wishes cache.
function calculateColumnsAndAppendWishes(wishes) {
    appendWishesToMain(wishes, Math.min(Math.max(Math.round($(window).width()/200),1),4))
}

function appendWishesToMain(wishes, columns) {
    let current_column = 1;
    $(".wishes-list").empty()
    for (let col = 0; col < columns; col++) {
        $(".wishes-list").append('<div class="wish-column" />')
    }
    $.each(wishes, function(index, wish){
        let $div = $("<div>").attr({"class":"wish-item" + (wish.claimed ? " wish-item--claimed" : "") + (wish.deleted ? " wish-item--deleted" : ""), "id": wish.id}).appendTo(".wish-column:nth-child("+current_column+")");
        if (wish.deleted) {
            $div.append($('<span class="wish-deleted-badge">').text('Slettet'));
        }
        if (wish.own && $("#select-wishes").length) {
            $('<input type="checkbox" class="wish-select">')
                .val(wish.id)
                .attr("aria-label", "Velg " + wish.title)
                .appendTo($div);
        }
        let $icons = $("<div>").addClass("wish-icons").appendTo($div);
        if (wish.claimed) {
            $icons.append('<i class="fa fa-check-circle icon-green"></i>')
        }
        else if (wish.desired) {
            $icons.append('<i class="fa-solid fa-star icon-gold"></i>')
        }
        // Show the list name as a label beneath the URL when the wish belongs to a named list.
        // The title is HTML-escaped via a temporary span before inserting.
        if (wish.list_title) {
            $div.append('<span class="wish-list-badge">' + $('<span>').text(wish.list_title).html() + '</span>');
        }
        $div.append('<img src="'+wish.img_url+'" alt="Produktbilde av ønsket">')
        $div.find("img").on("error", function() {
            $(this).attr("src", "/static/img/gift-default.png");
            var wishId = $div.attr("id");
            if (wishId) {
                ajaxCallCsrf("/api/wishes/" + wishId + "/report-broken-image", {
                    csrf_token: $("#csrf_token").val()
                });
            }
        }); 
        let $ul = $("<ul>").addClass("co-wisher-list list-no-style").appendTo($div);
        $ul.append('<li>'+ wish.first_name +'</li>');
        $.each(wish.co_wisher, function(i, co_wisher){
            $ul.append("<li>"+co_wisher+"</li>");
        });
        $div.append('<p class="wish-item-meta">' + ((wish.price) ? 'kr. ' + wish.price + ',- / ' : "") + wish.age + '</p>')
        $div.append('<a class="wish-item-meta", href="' + wish.url + '" target="_blank">' + wish.base_url + '</a>')
        let $h3 = $("<h3>").addClass("wish-item-title").appendTo($div);
        /*if (wish.desired) {
            $h3.append('<span>&#9733; </span>')
        }*/
        $h3.append(wish.title);
        if (wish.claim_status) {
            var $claimStatus = $('<select class="claim-status-select">')
                .attr('aria-label', 'Status for ' + wish.title)
                .data('wish-id', wish.id);
            [
                ['planned', 'Planlagt'],
                ['purchased', 'Kjøpt'],
                ['given', 'Gitt']
            ].forEach(function(option) {
                $claimStatus.append(
                    $('<option>').val(option[0]).text(option[1])
                );
            });
            $claimStatus.val(wish.claim_status);
            $claimStatus.on('change', updateClaimStatus);
            $div.append($claimStatus);
            if (wish.list_archived) {
                $div.append($('<span class="wish-list-badge">').text('Arkivert liste'));
            }
        }
        if (current_column < columns) {
            current_column++;
        }
        else {
            current_column = 1;
        }
    });
    // $(".wish-item").click(function() {  });
    $(".wish-item").on("click", function(event) {
        if ($("body").hasClass("selecting-wishes")) {
            if (!$(event.target).is(".wish-select")) {
                event.preventDefault();
                $(this).find(".wish-select").trigger("click");
            }
            return;
        }
        if (
            !$(this).hasClass("wish-item--deleted") &&
            !$(event.target).is("a") &&
            !$(event.target).closest("select, button, input, label").length
        ) {
            loadModal("/api/wish/" + this.id);
        }
    });
    restoreSelection();
}

// Fetch archived lists from the server and render collapsible panels in the
// archived-lists-section element (only present on the owner's own wish page).
function loadArchivedSection() {
    $.get('/api/lists', function(data) {
        var $section = $('#archived-lists-section');
        $section.empty();
        renderActiveLists($section, data.active || []);
        renderArchivedLists($section, data.archived || []);
    }).fail(function() {
        $('#archived-lists-section').html('<p>Kunne ikke laste listene.</p>');
    });
}

function renderActiveLists($section, active) {
    if (!active.length) {
        return;
    }
    $section.append($('<h2 class="archived-section-heading">').text('Aktive lister'));
    $.each(active, function(i, list) {
        var $item = $('<div class="archived-list-item active-list-item">');
        var statusText = list.closed
            ? 'hendelsen er over, men ønskene er fortsatt synlige'
            : 'arkiveres ' + list.archive_at;
        var $title = $('<h3 class="archived-list-title">');
        $title.append($('<span>').text(list.title));
        $title.append(
            $('<span class="list-meta">').text(
                ' (' + list.wish_count + ' ønsker, ' + statusText + ')'
            )
        );
        var $actions = $('<div class="list-lifecycle-actions">');
        $actions.append(
            $('<button class="btn btn-secondary">')
                .text('Forleng 7 dager')
                .on('click', function() { performListAction(list.id, 'extend'); })
        );
        $actions.append(
            $('<button class="btn btn-secondary">')
                .text('Arkiver nå')
                .on('click', function() {
                    if (confirm('Arkiver listen nå? Eksisterende claimsbeholdes.')) {
                        performListAction(list.id, 'archive');
                    }
                })
        );
        $item.append($title, $actions);
        $section.append($item);
    });
}

function renderArchivedLists($section, archived) {
    $section.append($('<h2 class="archived-section-heading">').text('Arkiverte lister'));
    if (!archived.length) {
        $section.append('<p>Ingen arkiverte lister.</p>');
        return;
    }
    $.each(archived, function(i, list) {
        var $item = $('<div class="archived-list-item">');
        var $title = $('<h3 class="archived-list-title">');
        $title.append($('<span>').text(list.title));
        $title.append(
            $('<span class="list-meta">').text(
                ' (' + list.wish_count + ' ønsker, arkivert ' + list.archived_at + ')'
            )
        );
        $title.append('<i class="fa fa-chevron-down archived-list-chevron"></i>');
        var $actions = $('<div class="list-lifecycle-actions">');
        $actions.append(
            $('<button class="btn btn-secondary">')
                .text('Bruk igjen')
                .on('click', function(event) {
                    event.stopPropagation();
                    openReuseListModal(list.id, $item);
                })
        );
        $actions.append(
            $('<button class="btn btn-secondary">')
                .text('Gjenopprett liste')
                .on('click', function(event) {
                    event.stopPropagation();
                    performListAction(list.id, 'restore');
                })
        );
        var $wishContainer = $('<div class="archived-wishes-container">').hide();
        $item.append($title, $actions, $wishContainer);
        $section.append($item);
        $title.on('click', function() {
            if ($wishContainer.is(':visible')) {
                $wishContainer.hide();
                $title.find('.archived-list-chevron').css('transform', '');
            } else {
                loadArchivedListWishes(list.id, $wishContainer);
                $wishContainer.show();
                $title.find('.archived-list-chevron').css('transform', 'rotate(180deg)');
            }
        });
    });
}

// Fetch and render wish cards for a single archived list into $container.
function loadArchivedListWishes(list_id, $container) {
    $container.html('<p>Laster...</p>');
    $.get('/api/lists/' + list_id + '/wishes', function(wishes) {
        $container.empty();
        if (!wishes || !wishes.length) {
            $container.append('<p>Ingen ønsker i denne listen.</p>');
            return;
        }
        var $grid = $('<div class="archived-wishes-grid">');
        $.each(wishes, function(i, wish) {
            var $card = $('<div class="archived-wish-card">');
            var safeTitle = $('<span>').text(wish.title).html();
            var $selection = $('<label class="archived-wish-select">');
            $selection.append(
                $('<input type="checkbox">')
                    .attr('data-wish-id', wish.id)
                    .prop('checked', !wish.claimed)
            );
            $selection.append($('<span>').text('Ta med i ny liste'));
            $card.append($selection);
            $card.append('<img src="' + wish.img_url + '" alt="' + safeTitle + '">');
            $card.append($('<h4>').text(wish.title));
            if (wish.claimed) {
                $card.append(
                    $('<span class="list-meta">').text(
                        'Var tatt (' + wish.claim_count + ')'
                    )
                );
            }
            $grid.append($card);
        });
        $container.append($grid);
    }).fail(function() {
        $container.html('<p>Kunne ikke laste ønsker.</p>');
    });
}

function performListAction(listId, action) {
    $.ajax({
        url: '/api/lists/' + listId + '/action',
        type: 'POST',
        contentType: 'application/json',
        data: JSON.stringify({action: action}),
    }).done(function() {
        loadArchivedSection();
    }).fail(function(xhr) {
        alert(xhr.responseJSON?.error || 'Kunne ikke oppdatere listen.');
    });
}

function openReuseListModal(listId, $sourceItem) {
    var selectedIds = $sourceItem.find(
        '.archived-wish-select input:checked'
    ).map(function() {
        return parseInt($(this).data('wish-id'), 10);
    }).get();
    loadModal('/api/lists/' + listId + '/reuse-modal').then(function() {
        var $form = $('#reuse-list-form');
        $form.data('selected-ids', selectedIds);
        $('#reuse-destination').on('change', function() {
            $('#reuse-new-list').toggle($(this).val() === 'new');
        });
        $('#reuse-list-template').on('change', function() {
            $('#reuse-custom-date').toggle($(this).val() === 'custom');
        });
        $('#reuse-new-list').toggle($('#reuse-destination').val() === 'new');
        $form.on('submit', submitReuseList);
    });
}

function submitReuseList(event) {
    event.preventDefault();
    var $form = $(this);
    var payload = {
        include_claimed: $('#reuse-include-claimed').is(':checked')
    };
    var selectedIds = $form.data('selected-ids') || [];
    if (selectedIds.length) {
        payload.wish_ids = selectedIds;
    }
    var destination = $('#reuse-destination').val();
    if (destination === 'new') {
        payload.new_list = {
            title: $('#reuse-list-title').val().trim(),
            template: $('#reuse-list-template').val(),
            expires_at: $('#reuse-list-expires').val()
        };
    } else {
        payload.destination_list_id = parseInt(destination, 10);
    }
    $('#reuse-list-error').hide();
    $.ajax({
        url: '/api/lists/' + $form.data('list-id') + '/reuse',
        type: 'POST',
        contentType: 'application/json',
        data: JSON.stringify(payload),
    }).done(function(result) {
        hideModalAndUpdateUrl();
        loadArchivedSection();
        alert(
            result.copied_count + ' ønsker kopiert til ' +
            result.destination_title + '.'
        );
    }).fail(function(xhr) {
        $('#reuse-list-error')
            .text(xhr.responseJSON?.error || 'Kunne ikke bruke listen igjen.')
            .show();
    });
}

function updateClaimStatus() {
    var $select = $(this);
    $.ajax({
        url: '/api/wishes/' + $select.data('wish-id') + '/claim-status',
        type: 'POST',
        contentType: 'application/json',
        data: JSON.stringify({status: $select.val()}),
    }).fail(function(xhr) {
        alert(xhr.responseJSON?.error || 'Kunne ikke oppdatere status.');
        requestWishes();
    });
}

// Open the move/copy modal for a wish belonging to an archived list.
function openMoveWishModal(wish_id) {
    loadModal("/api/wishes/" + wish_id + "/move-modal").then(function() {
        var $form = $('#move-wish-form');
        // Show inline new-list fields when "Opprett ny liste" is selected in the dropdown.
        $form.find('select[name="destination_list_id"]').on('change', function() {
            $('#new-list-inline').toggle($(this).val() === 'new');
        });
        // Hide/show the date picker for the inline new list based on template choice.
        $form.find('input[name="new_list_template"]').on('change', function() {
            $('#move-new-list-date-wrapper').toggle($(this).val() === 'custom');
        });
        $form.on('submit', submitMoveWishForm);
    });
}

// Submit the move/copy form and refresh the archived section and main wish list.
function submitMoveWishForm(event) {
    event.preventDefault();
    var $form = $('#move-wish-form');
    var wish_id = $form.data('wish-id');
    var action = $form.find('input[name="move_action"]:checked').val();
    var dest_value = $form.find('select[name="destination_list_id"]').val();
    var payload = { action: action };
    if (dest_value === 'new') {
        var new_template = $form.find('input[name="new_list_template"]:checked').val();
        payload.new_list = {
            title: $('#new-list-title').val().trim(),
            template: new_template,
        };
        if (new_template === 'custom') {
            payload.new_list.expires_at = $('#move-new-list-expires').val();
        }
    } else {
        payload.destination_list_id = parseInt(dest_value, 10);
    }
    $('#move-form-error').hide();
    $.ajax({
        url: '/api/wishes/' + wish_id + '/move',
        type: 'POST',
        contentType: 'application/json',
        data: JSON.stringify(payload),
    }).done(function() {
        hideModalAndUpdateUrl();
        loadArchivedSection();
        requestWishes();
    }).fail(function(xhr) {
        var msg = xhr.responseJSON && xhr.responseJSON.error
            ? xhr.responseJSON.error
            : 'Det oppstod en feil.';
        $('#move-form-error').text(msg).show();
    });
}