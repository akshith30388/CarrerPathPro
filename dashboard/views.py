from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.db.models import Count, Avg
import json
from users.models import CustomUser, StudentProfile, CounselorProfile
from assessments.models import AssessmentResult
from appointments.models import Appointment, Feedback
from recommendations.models import CareerRecommendation
from chat.models import Message
from .models import Resume
from .forms import ResumeForm


@login_required
def dashboard_redirect(request):
    """Redirect user to their appropriate dashboard."""
    user = request.user
    if user.role == 'admin' or user.is_staff:
        return redirect('dashboard:admin')
    elif user.role == 'counselor':
        return redirect('dashboard:counselor')
    else:
        return redirect('dashboard:student')


@login_required
def student_dashboard(request):
    """Student dashboard with overview stats."""
    if not request.user.is_student():
        return redirect('dashboard:redirect')

    user = request.user
    profile, _ = StudentProfile.objects.get_or_create(user=user)
    results = AssessmentResult.objects.filter(student=user)
    appointments = Appointment.objects.filter(student=user)
    recommendations = CareerRecommendation.objects.filter(student=user)
    unread_messages = Message.objects.filter(receiver=user, is_read=False).count()

    latest_result = results.first()
    top_recommendations = recommendations[:3]

    context = {
        'profile': profile,
        'total_assessments': results.count(),
        'latest_result': latest_result,
        'appointments': appointments[:5],
        'pending_appointments': appointments.filter(status='pending').count(),
        'confirmed_appointments': appointments.filter(status='confirmed').count(),
        'recommendations': top_recommendations,
        'unread_messages': unread_messages,
    }
    return render(request, 'dashboard/student.html', context)


@login_required
def counselor_dashboard(request):
    """Counselor dashboard."""
    if not request.user.is_counselor():
        return redirect('dashboard:redirect')

    user = request.user
    profile, _ = CounselorProfile.objects.get_or_create(user=user)
    appointments = Appointment.objects.filter(counselor=user)
    feedbacks = Feedback.objects.filter(counselor=user)
    unread_messages = Message.objects.filter(receiver=user, is_read=False).count()

    avg_rating = feedbacks.aggregate(avg=Avg('rating'))['avg'] or 0
    pending = appointments.filter(status='pending')
    confirmed = appointments.filter(status='confirmed')

    context = {
        'profile': profile,
        'total_appointments': appointments.count(),
        'pending_appointments': pending,
        'confirmed_appointments': confirmed.count(),
        'completed_appointments': appointments.filter(status='completed').count(),
        'feedbacks': feedbacks[:5],
        'avg_rating': round(avg_rating, 1),
        'unread_messages': unread_messages,
    }
    return render(request, 'dashboard/counselor.html', context)


@login_required
def admin_dashboard(request):
    """Admin dashboard with analytics."""
    if not (request.user.role == 'admin' or request.user.is_staff):
        return redirect('dashboard:redirect')

    total_students = CustomUser.objects.filter(role='student').count()
    total_counselors = CustomUser.objects.filter(role='counselor').count()
    total_appointments = Appointment.objects.count()
    total_assessments = AssessmentResult.objects.count()

    # Most popular career recommendations
    top_careers = (CareerRecommendation.objects
                   .values('recommended_career')
                   .annotate(count=Count('id'))
                   .order_by('-count')[:5])

    # Appointment status breakdown
    appointment_stats = {
        'pending': Appointment.objects.filter(status='pending').count(),
        'confirmed': Appointment.objects.filter(status='confirmed').count(),
        'completed': Appointment.objects.filter(status='completed').count(),
        'cancelled': Appointment.objects.filter(status='cancelled').count(),
    }

    recent_students = CustomUser.objects.filter(role='student').order_by('-date_joined')[:10]
    recent_appointments = Appointment.objects.order_by('-created_at')[:10]
    avg_feedback = Feedback.objects.aggregate(avg=Avg('rating'))['avg'] or 0

    context = {
        'total_students': total_students,
        'total_counselors': total_counselors,
        'total_appointments': total_appointments,
        'total_assessments': total_assessments,
        'top_careers': top_careers,
        'appointment_stats': appointment_stats,
        'recent_students': recent_students,
        'recent_appointments': recent_appointments,
        'avg_feedback': round(avg_feedback, 1),
    }
    return render(request, 'dashboard/admin.html', context)


@login_required
def resume_builder(request):
    """Build and save resume."""
    if not request.user.is_student():
        messages.error(request, 'Only students can build resumes.')
        return redirect('dashboard:redirect')

    resume, created = Resume.objects.get_or_create(
        student=request.user,
        defaults={
            'full_name': request.user.get_full_name() or request.user.username,
            'email': request.user.email,
        }
    )

    if request.method == 'POST':
        form = ResumeForm(request.POST, instance=resume)
        if form.is_valid():
            resume = form.save()
            # Process dynamic education entries
            edu_list = []
            edu_degrees = request.POST.getlist('edu_degree')
            edu_institutions = request.POST.getlist('edu_institution')
            edu_years = request.POST.getlist('edu_year')
            edu_grades = request.POST.getlist('edu_grade')
            for i in range(len(edu_degrees)):
                if edu_degrees[i]:
                    edu_list.append({
                        'degree': edu_degrees[i],
                        'institution': edu_institutions[i] if i < len(edu_institutions) else '',
                        'year': edu_years[i] if i < len(edu_years) else '',
                        'grade': edu_grades[i] if i < len(edu_grades) else '',
                    })
            resume.education = edu_list

            # Process dynamic experience entries
            exp_list = []
            exp_titles = request.POST.getlist('exp_title')
            exp_companies = request.POST.getlist('exp_company')
            exp_durations = request.POST.getlist('exp_duration')
            exp_descs = request.POST.getlist('exp_desc')
            for i in range(len(exp_titles)):
                if exp_titles[i]:
                    exp_list.append({
                        'title': exp_titles[i],
                        'company': exp_companies[i] if i < len(exp_companies) else '',
                        'duration': exp_durations[i] if i < len(exp_durations) else '',
                        'description': exp_descs[i] if i < len(exp_descs) else '',
                    })
            resume.experience = exp_list
            resume.save()
            messages.success(request, 'Resume saved successfully!')
            return redirect('dashboard:resume_preview')
    else:
        form = ResumeForm(instance=resume)

    return render(request, 'dashboard/resume_builder.html', {'form': form, 'resume': resume})


@login_required
def resume_preview(request):
    """Preview the generated resume."""
    resume = get_object_or_404(Resume, student=request.user)
    return render(request, 'dashboard/resume_preview.html', {'resume': resume})
