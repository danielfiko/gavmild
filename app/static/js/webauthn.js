function getCsrfToken() {
    return document.querySelector('meta[name="csrf-token"]')?.content || '';
}

async function fetchWebAuthnOptions(url, body = {}) {
    const response = await fetch(url, {
        method: 'POST',
        headers: {
            'Content-Type': 'application/json',
            'X-CSRFToken': getCsrfToken(),
        },
        body: JSON.stringify(body),
    });
    if (!response.ok) {
        throw new Error('Kunne ikke hente innloggingsalternativer.');
    }
    return response.json();
}

async function verifyWebAuthnResponse(url, responseBody) {
    return fetch(url, {
        method: 'POST',
        headers: {
            'Content-Type': 'application/json',
            'X-CSRFToken': getCsrfToken(),
        },
        body: JSON.stringify(responseBody),
    });
}

function showWebAuthnError(message) {
    const elemError = document.getElementById('error');
    if (elemError) {
        elemError.innerText = message;
    }
    $('.status-message-error').show();
}

function browserErrorDetails(error) {
    const cause = error.cause;
    return {
        name: cause?.name || error.name,
        code: error.code || cause?.code || null,
        message: cause?.message || error.message,
    };
}

async function beginAuthentication(useBrowserAutofill = false) {
    const { startAuthentication } = SimpleWebAuthnBrowser;
    const elemSuccess = document.getElementById('success');
    const elemError = document.getElementById('error');
    elemSuccess.innerHTML = '';
    elemError.innerHTML = '';

    const optionsJSON = await fetchWebAuthnOptions(
        '/webauthn/authentication-options',
        {email: document.getElementById('email')?.value || ''}
    );
    const authenticationResponse = await startAuthentication({
        optionsJSON,
        useBrowserAutofill,
    });
    const verificationResponse = await verifyWebAuthnResponse(
        '/webauthn/authentication-verification',
        authenticationResponse
    );
    const result = await verificationResponse.json();

    if (verificationResponse.ok && result.verified && result.redirect) {
        window.location.assign(result.redirect);
        return;
    }
    throw new WebAuthnVerificationError(
        result.msg || 'Innloggingen mislyktes. Prøv igjen.'
    );
}

class WebAuthnVerificationError extends Error {
    constructor(message) {
        super(message);
        this.name = 'WebAuthnVerificationError';
    }
}

let conditionalCeremonyActive = false;

function cancelConditionalCeremony() {
    if (!conditionalCeremonyActive) {
        return false;
    }
    SimpleWebAuthnBrowser.WebAuthnAbortService.cancelCeremony();
    conditionalCeremonyActive = false;
    return true;
}

$(document).ready(function() {
    const {
        browserSupportsWebAuthn,
        browserSupportsWebAuthnAutofill,
    } = SimpleWebAuthnBrowser;
    if (browserSupportsWebAuthn()) {
        $('.webauthn-login').css('display', 'flex');
        $('#webauth-authenticate').on('click', handleLogin);
        $('#webauth-register').on('click', handleRegistration);

        const emailInput = document.getElementById('email');
        if (emailInput && browserSupportsWebAuthnAutofill()) {
            conditionalCeremonyActive = true;
            beginAuthentication(true)
                .catch((error) => {
                    if (
                        error.name !== 'AbortError' &&
                        error.name !== 'NotAllowedError'
                    ) {
                        console.error('Conditional WebAuthn failed', error);
                    }
                })
                .finally(() => {
                    conditionalCeremonyActive = false;
                });

            emailInput.addEventListener('input', () => {
                if (emailInput.value.trim()) {
                    cancelConditionalCeremony();
                }
            });
        }
    }
});

async function handleRegistration() {
    const { startRegistration } = SimpleWebAuthnBrowser;
    const elemSuccess = document.getElementById('success');
    const elemError = document.getElementById('error');
    elemSuccess.innerHTML = '';
    elemError.innerHTML = '';
    $('.status-message-success').hide();
    $('.status-message-error').hide();

    try {
        const optionsJSON = await fetchWebAuthnOptions(
            '/webauthn/registration-options'
        );
        const attestationResponse = await startRegistration({ optionsJSON });
        const verificationResponse = await verifyWebAuthnResponse(
            '/webauthn/registration-verification',
            attestationResponse
        );

        if (verificationResponse.ok) {
            $('.add-key-container').html(await verificationResponse.text());
            return;
        }

        const result = await verificationResponse.json();
        showWebAuthnError(
            result.msg || 'Registreringen mislyktes. Prøv igjen.'
        );
    } catch (error) {
        const details = browserErrorDetails(error);
        console.error('WebAuthn registration failed', details);
        const message = details.name === 'InvalidStateError'
            ? 'Sikkerhetsnøkkelen er allerede registrert.'
            : 'Registreringen mislyktes. Prøv igjen.';
        showWebAuthnError(message);
    }
}

async function handleLogin() {
    const emailInput = document.getElementById('email');
    if (
        emailInput &&
        !emailInput.value.trim() &&
        conditionalCeremonyActive
    ) {
        emailInput.focus();
        showWebAuthnError(
            'Velg Gavmild-passkeyen som vises i e-postfeltet.'
        );
        return;
    }

    if (cancelConditionalCeremony()) {
        await new Promise((resolve) => window.setTimeout(resolve, 100));
    }
    try {
        await beginAuthentication(false);
    } catch (error) {
        const details = browserErrorDetails(error);
        if (details.name !== 'NotAllowedError') {
            console.error('WebAuthn authentication failed', details);
        }
        if (error.name === 'WebAuthnVerificationError') {
            showWebAuthnError(error.message);
        } else if (
            details.name === 'NotAllowedError' ||
            details.name === 'AbortError'
        ) {
            const email = document.getElementById('email')?.value.trim();
            showWebAuthnError(
                email
                    ? 'Passkeyen på denne enheten samsvarer ikke med en registrert Gavmild-nøkkel. Logg inn med passord og registrer passkeyen på nytt.'
                    : 'Fant ingen registrert passkey på denne enheten. Skriv inn e-postadressen for eksisterende nøkler, eller logg inn med passord og registrer passkeyen på nytt.'
            );
        } else if (details.name === 'SecurityError') {
            showWebAuthnError(
                'Nettleseren avviste sikkerhetsnøkkelen. Prøv en oppdatert nettleser.'
            );
        } else {
            showWebAuthnError('Innloggingen mislyktes eller ble avbrutt.');
        }
    }
}
