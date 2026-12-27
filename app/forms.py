import datetime
import random
from flask_wtf import FlaskForm
from flask_wtf.file import FileField, FileRequired, FileSize
from markupsafe import Markup
from wtforms import (
    StringField,
    PasswordField,
    EmailField,
    DateField,
    SubmitField,
    TextAreaField,
    BooleanField,
    HiddenField,
    SelectField,
    IntegerField,
    URLField,
    RadioField,
)
from wtforms.validators import (
    InputRequired,
    Length,
    ValidationError,
    Email,
    EqualTo,
    NumberRange,
    Optional,
)

from app import db
from app.auth.models import (
    User,
)  # TODO: Direct import of User model creates tight coupling between forms and models. Consider moving DB-dependent validation to the view layer.


def validate_username(username):
    existing_user = db.session.execute(
        db.select(User).where(User.username == username.data)
    ).scalar_one_or_none()

    if existing_user:
        raise ValidationError("Brukernavet finnes fra før. Velg et annet brukernavn")


def strip_whitespace(value: str | None) -> str | None:
    return value.strip() if value else value


def validate_bcrypt_length(form: FlaskForm, field: PasswordField) -> None:
    """Bcrypt rejects passwords longer than 72 bytes, and æ, ø and å take two each."""
    if len((field.data or "").encode("utf-8")) > 72:
        raise ValidationError("Passordet er for langt.")


class RegisterForm(FlaskForm):
    first_name = StringField(
        "Fornavn", validators=[InputRequired(), Length(min=1, max=50)]
    )
    last_name = StringField("Etternavn", validators=[Length(max=50)])
    email = EmailField(
        "E-post",
        validators=[InputRequired(), Email()],
        render_kw={"placeholder": "E-post"},
    )
    password = PasswordField(
        "Passord",
        validators=[InputRequired(), Length(min=8, max=90)],
        render_kw={"placeholder": "Passord"},
    )
    date_of_birth = DateField("Fødselsdato", validators=[InputRequired()])
    submit = SubmitField("Opprett konto")


class LoginForm(FlaskForm):
    email = EmailField(
        "E-post",
        validators=[InputRequired(), Email()],
        render_kw={"placeholder": "E-post"},
    )
    password = PasswordField(
        "Passord",
        validators=[InputRequired(), Length(min=8, max=90)],
        render_kw={"placeholder": "Passord"},
    )
    new_password = PasswordField(
        "Nytt passord",
        validators=[Length(min=0, max=90)],
        render_kw={"placeholder": "Nytt passord"},
    )
    remember_me = BooleanField("Husk meg", render_kw={"placeholder": "Husk meg"})
    submit = SubmitField("Logg inn")


class ChangePasswordForm(FlaskForm):
    new_password = PasswordField(
        "Nytt passord",
        validators=[Length(min=8, max=90)],
        render_kw={"placeholder": "Nytt passord"},
    )
    submit = SubmitField("Endre passord")


class ProfileForm(FlaskForm):
    first_name = StringField(
        "Fornavn",
        filters=[strip_whitespace],
        validators=[
            InputRequired(message="Fyll inn fornavn."),
            Length(min=1, max=50, message="Fornavn må være mellom 1 og 50 tegn."),
        ],
        render_kw={"autocomplete": "given-name"},
    )
    last_name = StringField(
        "Etternavn",
        filters=[strip_whitespace],
        validators=[Length(max=50, message="Etternavn kan ikke være over 50 tegn.")],
        render_kw={"autocomplete": "family-name"},
    )
    email = EmailField(
        "E-post",
        filters=[strip_whitespace],
        validators=[
            InputRequired(message="Fyll inn e-post."),
            Length(max=90, message="E-post kan ikke være over 90 tegn."),
            Email(message="Ugyldig e-postadresse."),
        ],
        render_kw={"autocomplete": "email"},
    )
    date_of_birth = DateField(
        "Fødselsdato",
        validators=[InputRequired(message="Fyll inn en gyldig fødselsdato.")],
        render_kw={"autocomplete": "bday"},
    )
    submit = SubmitField("Lagre profil")

    def validate_date_of_birth(self, field: DateField) -> None:
        if field.data is None:
            return
        if not datetime.date(1900, 1, 1) <= field.data <= datetime.date.today():
            raise ValidationError("Fødselsdato må være mellom 1. januar 1900 og i dag.")


class ProfilePictureForm(FlaskForm):
    picture = FileField(
        "Nytt profilbilde",
        validators=[
            FileRequired(message="Velg et bilde først."),
            FileSize(
                max_size=10 * 1024 * 1024, message="Bildet kan ikke være over 10 MB."
            ),
        ],
        render_kw={"accept": "image/*"},
    )
    submit = SubmitField("Lagre bildet")


class ProfilePasswordForm(FlaskForm):
    current_password = PasswordField(
        "Nåværende passord",
        validators=[
            InputRequired(message="Fyll inn nåværende passord."),
            validate_bcrypt_length,
        ],
        render_kw={"autocomplete": "current-password"},
    )
    new_password = PasswordField(
        "Nytt passord",
        validators=[
            InputRequired(message="Fyll inn nytt passord."),
            Length(min=8, message="Passordet må være på minst 8 tegn."),
            validate_bcrypt_length,
        ],
        render_kw={"autocomplete": "new-password"},
    )
    confirm_password = PasswordField(
        "Gjenta nytt passord",
        validators=[
            EqualTo(fieldname="new_password", message="Passordene er ikke like.")
        ],
        render_kw={"autocomplete": "new-password"},
    )
    submit = SubmitField("Bytt passord")


class WishForm(FlaskForm):
    wish_title = StringField(
        "Ønske",
        validators=[InputRequired(), Length(min=2, max=90)],
        id="title",
        render_kw={"placeholder": "Hva ønsker du deg?", "form": "wishform"},
    )
    wish_description = TextAreaField(
        "Detaljer",
        validators=[Length(min=0, max=255)],
        render_kw={"placeholder": "Farge, størrelse o.l.", "form": "wishform"},
        id="description",
    )
    wish_url = URLField(
        "Lenke",
        validators=[Length(min=0, max=255)],
        render_kw={
            "placeholder": "Lenke til nettside for produktet",
            "form": "wishform",
        },
        id="url",
    )
    wish_img_url = StringField(
        "Legg til nytt bilde",
        validators=[Length(min=0, max=255)],
        render_kw={"placeholder": "Lenke til bilde av produktet", "form": "wishform"},
        id="img_url",
    )
    desired = BooleanField(Markup(" Ønsker meg mest"), render_kw={"form": "wishform"})
    co_wisher = HiddenField("Ønsk sammen med", render_kw={"form": "wishform"})
    quantity = SelectField(
        "Antall", render_kw={"form": "wishform"}, choices=[(i, i) for i in range(1, 11)]
    )
    price = IntegerField(
        "Pris",
        render_kw={"form": "wishform", "placeholder": "Pr. stk.", "min": 0},
        validators=[NumberRange(max=1000000), Optional()],
    )
    list_id = SelectField(
        "Ønskeliste",
        coerce=int,
        validators=[InputRequired(message="Velg en ønskeliste.")],
        choices=[],
        render_kw={"form": "wishform"},
    )
    edit_id = HiddenField(render_kw={"form": "wishform"})
    submit = SubmitField("Lagre", render_kw={"form": "wishform"})


class MyBaseForm(FlaskForm):
    class Meta:
        locales = ["nb"]

        def get_translations(self, form):
            return super(FlaskForm.Meta, self).get_translations(form)


class WishListForm(MyBaseForm):
    title = StringField(
        "Listenavn",
        validators=[
            InputRequired(),
            Length(min=2, max=90, message="Listenavn må være mellom 2 og 90 tegn."),
        ],
        id="title",
        render_kw={"form": "list_form"},
    )
    template = RadioField(
        "Mal",
        choices=[
            ("christmas", "Jul"),
            ("birthday", "Bursdag"),
            ("custom", "Egendefinert"),
        ],
        default="custom",
        render_kw={"form": "list_form"},
    )
    private = RadioField(
        "Privat liste?",
        choices=["Ja", "Nei"],
        default="Nei",
        render_kw={"form": "list_form"},
    )
    expires_at = DateField(
        "Dato for hendelsen",
        validators=[Optional()],
        render_kw={"form": "list_form"},
    )
    submit = SubmitField("Lagre", render_kw={"form": "list_form"})

    @staticmethod
    def get_title_placeholder():
        return random.choice(
            [
                "Min drømmeønskeliste: Alt jeg ønsker meg!",
                f"Fremtidige skatter: Min ønskeliste {datetime.date.today().year}",
                "Gavetips: Det jeg ønsker meg akkurat nå",
                "Ønsker og drømmer: Min ultimate ønskeliste",
                "Juleønsker: Ønsker meg til høytiden",
                "Bursdagsønsker: Gaver som vil glede meg",
                "Min elleville ønskeliste: Alt jeg drømmer om",
                "Gavetrangen: Ønsker meg disse skattene",
                "Skjem meg bort: Tingene jeg ønsker meg mest",
                "Favorittønsker: Det jeg virkelig drømmer om",
                "Luksusønskeliste: Gaver fra mine drømmer",
                "En verden av ønsker: Mitt ønskeliste-eventyr",
                "Hjemmeønsker: Skatter for mitt eget rike",
                "Gavetips til meg: Min personlige ønskeliste",
                "Skatter av mitt hjerte: Ønsker meg disse gavene",
            ]
        )


class AjaxForm(FlaskForm):
    # Claiming
    claimed_wish_id = StringField(render_kw={"type": "hidden"}, id="claimed_wish_id")
    unclaim_btn = SubmitField("Ikke ta", render_kw={"class": "button"})
    claim_btn = SubmitField("Ta", render_kw={"class": "button"})
    # Typeahead
    searchbox = StringField(id="livebox")
    # Filter for ønsker
    filter = StringField(render_kw={"type": "hidden"})
    # API for henting av ønsker
    wish_id = IntegerField()
    columns = IntegerField()


class GuestClaimForm(FlaskForm):
    guest_name = StringField(
        "Navnet ditt",
        filters=[lambda value: value.strip() if value else value],
        validators=[
            InputRequired(message="Skriv navnet ditt for å ta ønsket."),
            Length(min=2, max=40, message="Navnet må være mellom 2 og 40 tegn."),
        ],
    )


class TelegramConnectForm(FlaskForm):
    pass


class APIform(FlaskForm):
    pass  # TODO: Implementer


class CredentialForm(FlaskForm):
    entry_id = IntegerField(validators=[InputRequired()])
    label = StringField(validators=[Optional(), Length(min=2, max=90)])
    submit = SubmitField("Lagre")
