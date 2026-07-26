package com.nycfood.explorer

import android.os.Bundle
import android.text.SpannableStringBuilder
import android.text.Spanned
import android.text.style.ForegroundColorSpan
import android.text.style.StyleSpan
import android.view.LayoutInflater
import android.view.View
import android.view.ViewGroup
import android.widget.TextView
import android.widget.Toast
import androidx.appcompat.app.AppCompatActivity
import androidx.lifecycle.lifecycleScope
import androidx.recyclerview.widget.RecyclerView
import androidx.viewpager2.widget.ViewPager2
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext

// shared by the detail screen and the report screens
const val GREEN = 0xFF2E7D32.toInt()
const val AMBER = 0xFFF9A825.toInt()
const val RED = 0xFFC62828.toInt()
const val GRAY = 0xFF757575.toInt()

fun gradeColor(grade: String?) = when (grade) {
    "A" -> GREEN
    "B" -> AMBER
    "C" -> RED
    else -> GRAY
}

/** NYC grading cutoffs: A is 0-13, B is 14-27, C is 28+. */
fun scoreColor(score: Double) = when {
    score <= 13 -> GREEN
    score <= 27 -> AMBER
    else -> RED
}

class RestaurantActivity : AppCompatActivity() {

    private val adapter = InspectionAdapter()

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        setContentView(R.layout.activity_restaurant)

        supportActionBar?.setDisplayHomeAsUpEnabled(true)

        val camis = intent.getLongExtra("camis", -1L)
        title = intent.getStringExtra("name") ?: "Restaurant"

        val nameText = findViewById<TextView>(R.id.nameText)
        val addressText = findViewById<TextView>(R.id.addressText)
        val cuisineText = findViewById<TextView>(R.id.cuisineText)
        val outdoorBadge = findViewById<TextView>(R.id.outdoorBadge)
        val scoreCircle = findViewById<TextView>(R.id.scoreCircle)
        val pageIndicator = findViewById<TextView>(R.id.pageIndicator)
        val pager = findViewById<ViewPager2>(R.id.inspectionPager)
        pager.adapter = adapter

        pager.registerOnPageChangeCallback(object : ViewPager2.OnPageChangeCallback() {
            override fun onPageSelected(position: Int) {
                pageIndicator.text =
                    "Inspection ${position + 1} of ${adapter.itemCount} — swipe for older"
            }
        })

        lifecycleScope.launch {
            try {
                val d = withContext(Dispatchers.IO) { Api.service.detail(camis) }

                nameText.text = d.dba
                addressText.text = listOfNotNull(d.building, d.street, d.boro, d.zipcode)
                    .joinToString(" ")
                cuisineText.text = d.cuisine ?: ""
                cuisineText.visibility = if (d.cuisine == null) View.GONE else View.VISIBLE

                if (d.outdoor == null) {
                    outdoorBadge.text = "🚫 No outdoor dining"
                    outdoorBadge.backgroundTintList =
                        android.content.res.ColorStateList.valueOf(GRAY)
                } else {
                    val alcohol = if (d.outdoor.qualifyAlcohol == true) "  ·  🍷 alcohol" else ""
                    outdoorBadge.text =
                        "🌿 Outdoor dining: ${d.outdoor.seatingInterest ?: "yes"}$alcohol"
                    outdoorBadge.backgroundTintList =
                        android.content.res.ColorStateList.valueOf(GREEN)
                }

                // Inspections arrive newest-first. Colour the circle from the same
                // score it displays: an older graded inspection must not make a
                // bad recent score look green.
                val latestScore = d.inspections.firstOrNull { it.score != null }?.score
                scoreCircle.text = latestScore?.toString() ?: "—"
                scoreCircle.backgroundTintList = android.content.res.ColorStateList.valueOf(
                    latestScore?.let { scoreColor(it.toDouble()) } ?: GRAY)

                adapter.submit(d.inspections)
                pageIndicator.text =
                    if (d.inspections.isEmpty()) "No inspections on record"
                    else "Inspection 1 of ${d.inspections.size} — swipe for older"
            } catch (e: Exception) {
                Toast.makeText(this@RestaurantActivity,
                    "Failed to load: ${e.message}", Toast.LENGTH_LONG).show()
            }
        }
    }

    override fun onSupportNavigateUp(): Boolean {
        finish()  // return to the search screen, preserving its results
        return true
    }
}

class InspectionAdapter : RecyclerView.Adapter<InspectionAdapter.VH>() {

    private var items: List<Inspection> = emptyList()

    fun submit(newItems: List<Inspection>) {
        items = newItems
        notifyDataSetChanged()
    }

    class VH(view: View) : RecyclerView.ViewHolder(view) {
        val date: TextView = view.findViewById(R.id.inspectionDate)
        val grade: TextView = view.findViewById(R.id.gradeBadge)
        val score: TextView = view.findViewById(R.id.scoreText)
        val violations: TextView = view.findViewById(R.id.violationsText)
    }

    override fun onCreateViewHolder(parent: ViewGroup, viewType: Int): VH {
        val v = LayoutInflater.from(parent.context)
            .inflate(R.layout.item_inspection_page, parent, false)
        return VH(v)
    }

    override fun onBindViewHolder(holder: VH, position: Int) {
        val i = items[position]

        holder.date.text = "📅 ${i.date}"

        holder.grade.text = i.grade ?: "—"
        holder.grade.backgroundTintList =
            android.content.res.ColorStateList.valueOf(gradeColor(i.grade))

        holder.score.text =
            if (i.score == null) "No score recorded"
            else "Score: ${i.score} (lower = cleaner)"

        if (i.violations.isEmpty()) {
            holder.violations.text = "✅ No violations found"
        } else {
            // critical violations in bold red, the rest in normal text
            val sb = SpannableStringBuilder()
            for (v in i.violations) {
                val start = sb.length
                val mark = if (v.critical) "⚠ " else "• "
                sb.append("$mark${v.code}  ${v.description}\n")
                if (v.critical) {
                    sb.setSpan(ForegroundColorSpan(RED), start, sb.length,
                        Spanned.SPAN_EXCLUSIVE_EXCLUSIVE)
                    sb.setSpan(StyleSpan(android.graphics.Typeface.BOLD),
                        start, start + mark.length + v.code.length,
                        Spanned.SPAN_EXCLUSIVE_EXCLUSIVE)
                }
            }
            holder.violations.text = sb
        }
    }

    override fun getItemCount() = items.size
}
