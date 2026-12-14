from django import forms
from django.contrib.auth import get_user_model
from django.contrib.auth.forms import AuthenticationForm, UserCreationForm

User = get_user_model()


class LoginForm(AuthenticationForm):
    remember = forms.BooleanField(required=False, initial=True, label="Keep me signed in")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["username"].widget.attrs.update({"placeholder": "Username", "autocomplete": "username", "autofocus": True})
        self.fields["password"].widget.attrs.update({"placeholder": "Password", "autocomplete": "current-password"})
        self.error_messages["invalid_login"] = "Wrong username or password. Please try again."


class SignUpForm(UserCreationForm):
    first_name = forms.CharField(max_length=60, label="First name")
    last_name = forms.CharField(max_length=60, label="Last name")
    email = forms.EmailField(label="Email")

    class Meta:
        model = User
        fields = ("first_name", "last_name", "username", "email")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        hints = {"first_name": "First name", "last_name": "Last name", "username": "Choose a username", "email": "you@pharmacy.tn",
                 "password1": "Create a password", "password2": "Repeat the password"}
        for name, field in self.fields.items():
            field.widget.attrs["placeholder"] = hints.get(name, field.label)
        self.fields["password1"].widget.attrs["autocomplete"] = "new-password"
        self.fields["password2"].widget.attrs["autocomplete"] = "new-password"
        self.fields["username"].help_text = ""
        self.fields["password1"].help_text = ""
        self.fields["password2"].help_text = ""

    def clean_email(self):
        email = self.cleaned_data["email"].strip().lower()
        if User.objects.filter(email__iexact=email).exists():
            raise forms.ValidationError("An account with this email already exists.")
        return email
