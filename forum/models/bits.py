from django.db import models


class BitsAward(models.Model):
    class Reason(models.TextChoices):
        POST = 'post', 'Published a post'
        SOLUTION = 'solution', 'Submitted a solution'
        COMMENT = 'comment', 'Wrote a comment'
        POST_UPVOTE = 'post_upvote', 'Post received an upvote'
        POST_REPLY = 'post_reply', 'Post received a reply'
        POST_VIEWS = 'post_views', 'Post reached unique readers'
        ACCEPTED_SOLUTION = 'accepted_solution', 'Solution was accepted'

    user = models.ForeignKey('forum.User', on_delete=models.CASCADE, related_name='bits_awards')
    reason = models.CharField(max_length=20, choices=Reason.choices)
    amount = models.IntegerField()
    key = models.CharField(max_length=100, unique=True)
    post = models.ForeignKey('forum.Post', on_delete=models.SET_NULL, null=True, blank=True, related_name='+')
    solution = models.ForeignKey('forum.Solution', on_delete=models.SET_NULL, null=True, blank=True, related_name='+')
    comment = models.ForeignKey('forum.Comment', on_delete=models.SET_NULL, null=True, blank=True, related_name='+')
    created_at = models.DateTimeField(auto_now_add=True)
    reversed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ['-created_at']
        indexes = [models.Index(fields=['post', 'reason'])]

    def __str__(self):
        return f'{self.amount:+d} bits to {self.user_id} ({self.key})'


class PostView(models.Model):
    post = models.ForeignKey('forum.Post', on_delete=models.CASCADE, related_name='unique_views')
    user = models.ForeignKey('forum.User', on_delete=models.CASCADE, related_name='post_views')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ('post', 'user')


class NameColorUnlock(models.Model):
    user = models.ForeignKey('forum.User', on_delete=models.CASCADE, related_name='name_color_unlocks')
    color = models.CharField(max_length=20)
    price_paid = models.PositiveIntegerField()
    purchased_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ('user', 'color')
