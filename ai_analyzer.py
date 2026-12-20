
import os
import time
import json
import re
from dotenv import load_dotenv
from google import genai

load_dotenv()

API_KEY = os.getenv("GEMINI_API_KEY")
MODEL = os.getenv("GEMINI_MODEL", "gemini-3.6-flash")

if not API_KEY:
    raise ValueError("Gemini API key not found!")

client = genai.Client(api_key=API_KEY)


def get_gemini_json(prompt):
    """Call Gemini and safely convert its JSON response into a dictionary."""

    response = None

    for attempt in range(3):
        try:
            response = client.models.generate_content(
                model=MODEL,
                contents=prompt
            )
            break

        except Exception as e:
            if "503" in str(e) or "UNAVAILABLE" in str(e):
                print(f"Gemini unavailable. Retry {attempt + 1}/3")

                if attempt == 2:
                    raise

                time.sleep(3)
            else:
                raise

    if not response or not response.text:
        raise ValueError("Gemini returned an empty response.")

    result = response.text.strip()
    result = re.sub(r"^```(?:json)?\s*", "", result)
    result = re.sub(r"\s*```$", "", result)

    # Handle any extra text around a JSON object.
    start = result.find("{")
    end = result.rfind("}")

    if start == -1 or end == -1:
        raise ValueError("Gemini returned invalid JSON.")

    result = result[start:end + 1]

    try:
        data = json.loads(result)
    except json.JSONDecodeError:
        raise ValueError("Gemini returned invalid JSON.")

    if not isinstance(data, dict):
        raise ValueError("Invalid AI analysis format.")

    return data


def analyze_resume(resume_text):

    if not resume_text or not resume_text.strip():
        raise ValueError("Resume text cannot be empty.")

    prompt = f"""
    Analyze the following resume professionally.

    Return ONLY valid JSON. Do not use Markdown.

    Use this exact structure:

    {{
        "professional_summary": "",
        "technical_skills": [],
        "programming_languages": [],
        "frameworks": [],
        "databases": [],
        "tools_and_platforms": [],
        "soft_skills": [],
        "education": [],
        "work_experience": [],
        "projects": [],
        "certifications": [],
        "strengths": [],
        "missing_information": [],
        "suggestions": [],
        "resume_score": 0
    }}

    Instructions:

    1. Extract technical skills actually mentioned.
    2. Do not restrict skills to a predefined list.
    3. Categorize languages, frameworks, databases and tools separately.
    4. Identify soft skills only when supported by the resume.
    5. Extract education, internships, experience and projects.
    6. Identify missing or incomplete resume sections.
    7. Give practical improvement suggestions.
    8. Give a general resume quality score from 0 to 100.
    9. Do not invent qualifications or experience.
    10. Use empty arrays or "Not mentioned" when information is unavailable.
    11. Return valid JSON only.

    Resume:
    {resume_text}
    """

    analysis = get_gemini_json(prompt)

    required_fields = [
        "professional_summary",
        "technical_skills",
        "programming_languages",
        "frameworks",
        "databases",
        "tools_and_platforms",
        "soft_skills",
        "education",
        "work_experience",
        "projects",
        "certifications",
        "strengths",
        "missing_information",
        "suggestions",
        "resume_score"
    ]

    for field in required_fields:
        if field not in analysis:
            analysis[field] = (
                "" if field == "professional_summary" else []
            )

    # Combine skill categories without duplicates.
    skill_categories = [
        "technical_skills",
        "programming_languages",
        "frameworks",
        "databases",
        "tools_and_platforms"
    ]

    all_skills = []

    for category in skill_categories:
        values = analysis.get(category, [])

        if isinstance(values, list):
            all_skills.extend(values)

    analysis["technical_skills"] = list(dict.fromkeys(
        str(skill).strip()
        for skill in all_skills
        if str(skill).strip()
    ))

    try:
        analysis["resume_score"] = max(
            0, min(100, int(analysis["resume_score"]))
        )
    except (ValueError, TypeError):
        analysis["resume_score"] = 0

    return analysis


def analyze_resume_for_role(resume_text, target_role, general_analysis=None):
    """
    Compare the resume against a user-selected job role.
    This does not replace the general resume analysis.
    """

    if not resume_text or not resume_text.strip():
        raise ValueError("Resume text cannot be empty.")

    if not target_role or not target_role.strip():
        raise ValueError("Please provide a target job role.")

    general_summary = ""

    if isinstance(general_analysis, dict):
        general_summary = json.dumps(general_analysis, ensure_ascii=False)

    prompt = f"""
    You are an experienced technical recruiter and resume evaluator.

    Evaluate the candidate's resume specifically for this job role:
    {target_role}

    Use the resume evidence. Do not assume that the candidate has
    skills, qualifications, projects or experience that are not present.

    Return ONLY valid JSON in this exact structure:

    {{
        "target_role": "{target_role}",
        "role_match_score": 0,
        "suitability": "",
        "matching_skills": [],
        "missing_skills": [],
        "relevant_projects": [],
        "relevant_experience": [],
        "strengths_for_role": [],
        "improvement_suggestions": [],
        "learning_recommendations": [],
        "role_summary": ""
    }}

    Evaluation instructions:

    1. Give a role match score from 0 to 100.
    2. Consider skills, education, projects and experience relevant to the role.
    3. List matching skills only when supported by the resume.
    4. List important missing skills for this role separately.
    5. Identify relevant projects and experience from the resume.
    6. Do not mark a skill as missing if it is clearly present under
       another name or equivalent wording.
    7. Do not invent experience or qualifications.
    8. Give practical recommendations to improve suitability.
    9. Use one suitability label:
       Excellent Match, Good Match, Partial Match, or Low Match.
    10. Return valid JSON only.

    GENERAL RESUME ANALYSIS:
    {general_summary}

    ORIGINAL RESUME:
    {resume_text}
    """

    result = get_gemini_json(prompt)

    required_fields = [
        "target_role",
        "role_match_score",
        "suitability",
        "matching_skills",
        "missing_skills",
        "relevant_projects",
        "relevant_experience",
        "strengths_for_role",
        "improvement_suggestions",
        "learning_recommendations",
        "role_summary"
    ]

    for field in required_fields:
        if field not in result:
            result[field] = (
                "" if field in ["target_role", "suitability", "role_summary"]
                else []
            )

    try:
        result["role_match_score"] = max(
            0, min(100, int(result["role_match_score"]))
        )
    except (ValueError, TypeError):
        result["role_match_score"] = 0

    # Ensure list fields have the correct type.
    list_fields = [
        "matching_skills",
        "missing_skills",
        "relevant_projects",
        "relevant_experience",
        "strengths_for_role",
        "improvement_suggestions",
        "learning_recommendations"
    ]

    for field in list_fields:
        if not isinstance(result[field], list):
            result[field] = []

    result["target_role"] = target_role.strip()

    return result


if __name__ == "__main__":

    sample_resume = """
    Computer Science Engineering Student

    Skills: Java, Python, SQL, React, MongoDB,
    Docker, GitHub and AWS.

    Projects:
    Hostel Management Android Application.

    Internship:
    Web Development Internship.

    Education:
    B.E. Computer Science Engineering.
    """

    general_result = analyze_resume(sample_resume)

    role_result = analyze_resume_for_role(
        sample_resume,
        "Python Developer",
        general_result
    )

    print("\n===== GENERAL RESUME ANALYSIS =====")
    print(json.dumps(general_result, indent=4))

    print("\n===== ROLE-BASED ANALYSIS =====")
    print(json.dumps(role_result, indent=4))
