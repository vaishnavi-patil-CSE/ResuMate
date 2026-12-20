
from flask import Flask, render_template, request
import os
import re
import json
import tempfile
import pdfplumber
from werkzeug.utils import secure_filename

from ai_analyzer import analyze_resume, analyze_resume_for_role

app = Flask(__name__)

UPLOAD_FOLDER = "uploads"
ALLOWED_EXTENSIONS = {"pdf"}

app.config["UPLOAD_FOLDER"] = UPLOAD_FOLDER
os.makedirs(UPLOAD_FOLDER, exist_ok=True)


def allowed_file(filename):
    return (
        "." in filename
        and filename.rsplit(".", 1)[1].lower() in ALLOWED_EXTENSIONS
    )


def validate_contact(text):
    email_pattern = r'\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b'
    phone_pattern = r'(?<!\d)(?:\+91[\s-]?)?[6-9]\d{9}(?!\d)'

    email_found = bool(re.search(email_pattern, text))
    phone_found = bool(re.search(phone_pattern, text))

    return email_found, phone_found


def get_text(value):
    if isinstance(value, str):
        return value.strip()

    if isinstance(value, list):
        return " ".join(get_text(item) for item in value)

    if isinstance(value, dict):
        return " ".join(get_text(item) for item in value.values())

    return ""


def calculate_ats_score(analysis, email_found, phone_found):

    skills = analysis.get("technical_skills", [])
    skills = skills if isinstance(skills, list) else []

    skill_count = len(set(
        str(skill).strip().lower()
        for skill in skills
        if str(skill).strip()
    ))

    skill_score = min(20, round((skill_count / 8) * 20))

    education = analysis.get("education", [])
    education = education if isinstance(education, list) else []

    education_score = 0

    if education:
        education_score = 5
        education_text = get_text(education[0]).lower()

        if any(word in education_text for word in
               ["bachelor", "b.e", "b.tech", "degree", "diploma"]):
            education_score += 4

        if any(word in education_text for word in
               ["college", "university", "institution"]):
            education_score += 3

        if any(word in education_text for word in
               ["year", "202", "cgpa", "percentage", "aggregate"]):
            education_score += 3

    education_score = min(15, education_score)

    projects = analysis.get("projects", [])
    projects = projects if isinstance(projects, list) else []

    project_score = 0

    if projects:
        project_score += min(6, len(projects) * 3)

        project_descriptions = " ".join(
            get_text(project) for project in projects
        )

        if len(project_descriptions) > 100:
            project_score += 5

        if any(word in project_descriptions.lower()
               for word in ["developed", "built", "created", "implemented"]):
            project_score += 4

        if any(word in project_descriptions.lower()
               for word in ["android", "python", "java", "html",
                            "css", "database", "javascript", "sql"]):
            project_score += 5

    project_score = min(20, project_score)

    experience = analysis.get("work_experience", [])
    experience = experience if isinstance(experience, list) else []

    experience_score = 0

    if experience:
        experience_score += min(6, len(experience) * 2)

        experience_text = " ".join(
            get_text(item) for item in experience
        )

        if len(experience_text) > 100:
            experience_score += 5

        if any(word in experience_text.lower()
               for word in ["intern", "developer", "engineer", "trainee"]):
            experience_score += 4

        if any(word in experience_text.lower()
               for word in ["developed", "designed", "worked", "created"]):
            experience_score += 5

    experience_score = min(20, experience_score)

    contact_score = (
        (5 if email_found else 0)
        + (5 if phone_found else 0)
    )

    certifications = analysis.get("certifications", [])
    certifications = certifications if isinstance(certifications, list) else []

    certification_score = min(5, len(certifications) * 2)

    summary = get_text(analysis.get("professional_summary", ""))
    summary_score = 0

    if summary:
        summary_score += 4

        if len(summary) >= 80:
            summary_score += 3

        if len(summary.split()) >= 20:
            summary_score += 3

    summary_score = min(10, summary_score)

    total_score = (
        skill_score
        + education_score
        + project_score
        + experience_score
        + contact_score
        + certification_score
        + summary_score
    )

    breakdown = {
        "Technical Skills": skill_score,
        "Education": education_score,
        "Projects": project_score,
        "Experience": experience_score,
        "Contact Information": contact_score,
        "Certifications": certification_score,
        "Professional Summary": summary_score
    }

    return total_score, breakdown


@app.route("/", methods=["GET", "POST"])
def home():

    if request.method == "POST":

        if "resume" not in request.files:
            return "<h3>Please upload a resume.</h3>", 400

        file = request.files["resume"]

        if file.filename == "":
            return "<h3>No file selected.</h3>", 400

        if not allowed_file(file.filename):
            return "<h3>Please upload a PDF file only.</h3>", 400

        # Optional. Empty means general analysis only.
        target_role = request.form.get("job_role", "").strip()

        filepath = None

        try:
            original_filename = secure_filename(file.filename)

            if not original_filename:
                return "<h3>Invalid filename.</h3>", 400

            fd, filepath = tempfile.mkstemp(
                suffix=".pdf",
                dir=app.config["UPLOAD_FOLDER"]
            )
            os.close(fd)

            file.save(filepath)

            extracted_text = ""

            with pdfplumber.open(filepath) as pdf:
                for page in pdf.pages:
                    page_text = page.extract_text()
                    if page_text:
                        extracted_text += page_text + "\n"

            if not extracted_text.strip():
                return (
                    "<h3>No readable text found. "
                    "Please upload a text-based PDF.</h3>",
                    400
                )

            email_found, phone_found = validate_contact(extracted_text)

            # Always run the existing general analysis.
            ai_analysis = analyze_resume(extracted_text)

            detected_skills = ai_analysis.get("technical_skills", [])

            if not isinstance(detected_skills, list):
                detected_skills = []

            detected_skills = list(dict.fromkeys(
                str(skill).strip()
                for skill in detected_skills
                if str(skill).strip()
            ))

            ai_analysis["technical_skills"] = detected_skills

            score, score_breakdown = calculate_ats_score(
                ai_analysis,
                email_found,
                phone_found
            )

            ai_score = ai_analysis.get("resume_score", 0)

            if score >= 80:
                feedback = "Excellent Resume"
            elif score >= 60:
                feedback = "Good Resume"
            elif score >= 40:
                feedback = "Average Resume"
            else:
                feedback = "Needs Improvement"

            # Optional second Gemini analysis.
            role_analysis = None

            if target_role:
                role_analysis = analyze_resume_for_role(
                    extracted_text,
                    target_role,
                    ai_analysis
                )

            missing_information = ai_analysis.get(
                "missing_information", []
            )

            suggestions = ai_analysis.get("suggestions", [])
            soft_skills = ai_analysis.get("soft_skills", [])

            # Preserve the existing result template variables.
            missing_skills = []

            if role_analysis:
                missing_skills = role_analysis.get("missing_skills", [])

            print("\n===== GENERAL RESUME ANALYSIS =====")
            print("Detected Skills:", detected_skills)
            print("Python ATS Score:", score)
            print("AI Resume Score:", ai_score)

            if role_analysis:
                print("\n===== ROLE-BASED ANALYSIS =====")
                print(json.dumps(role_analysis, indent=4))

            return render_template(
                "result.html",
                score=score,
                ai_score=ai_score,
                score_breakdown=score_breakdown,
                skills=detected_skills,
                missing=missing_skills,
                soft_skills=soft_skills,
                missing_information=missing_information,
                suggestions=suggestions,
                email_found=email_found,
                phone_found=phone_found,
                feedback=feedback,
                ai_analysis=ai_analysis,
                target_role=target_role,
                role_analysis=role_analysis
            )

        except Exception as e:
            print("\nResume Analysis Error:", str(e))

            return (
                "<h3>Something went wrong while analyzing "
                "your resume. Please try again.</h3>",
                500
            )

        finally:
            if filepath and os.path.exists(filepath):
                try:
                    os.remove(filepath)
                except OSError as cleanup_error:
                    print("File Cleanup Error:", cleanup_error)

    return render_template("index.html")


if __name__ == "__main__":
    app.run(debug=True)
