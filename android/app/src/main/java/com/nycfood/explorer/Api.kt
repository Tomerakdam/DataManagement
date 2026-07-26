package com.nycfood.explorer

import com.google.gson.annotations.SerializedName
import retrofit2.Retrofit
import retrofit2.converter.gson.GsonConverterFactory
import retrofit2.http.GET
import retrofit2.http.Path
import retrofit2.http.Query

// ---------------------------------------------------------------
// 10.0.2.2 = the host PC's localhost as seen from the Android
// emulator. For a physical phone on the same Wi-Fi, replace with
// your PC's LAN IP, e.g. "http://192.168.1.23:5000/"
// (find it with `ipconfig` -> IPv4 Address).
// ---------------------------------------------------------------
const val BASE_URL = "http://10.0.2.2:5000/"

data class RestaurantHit(
    val camis: Long,
    val dba: String,
    val boro: String,
    val cuisine: String?,
    val sim: Double?
)

data class Violation(
    val code: String,
    val description: String,
    val critical: Boolean
)

data class Inspection(
    val date: String,
    val type: String?,
    val score: Int?,
    val grade: String?,
    val violations: List<Violation>
)

data class Outdoor(
    @SerializedName("seating_interest") val seatingInterest: String?,
    @SerializedName("approved_sidewalk") val approvedSidewalk: Boolean?,
    @SerializedName("approved_roadway") val approvedRoadway: Boolean?,
    @SerializedName("qualify_alcohol") val qualifyAlcohol: Boolean?
)

data class RestaurantDetail(
    val camis: Long,
    val dba: String,
    val boro: String,
    val building: String?,
    val street: String?,
    val zipcode: String?,
    val cuisine: String?,
    val inspections: List<Inspection>,
    val outdoor: Outdoor?
)

data class Segment(
    val segment: String,
    val restaurants: Int,
    @SerializedName("avg_latest_score") val avgLatestScore: Double,
    @SerializedName("pct_grade_a") val pctGradeA: Double
)

data class MapPoint(
    val camis: Long,
    val dba: String,
    val latitude: Double,
    val longitude: Double,
    val score: Int?,
    val grade: String?
)

// CLI feature 8: filtered search (latest graded inspection per restaurant)
data class FindResult(
    val camis: Long,
    val dba: String,
    val street: String?,
    val boro: String?,
    val cuisine: String?,
    val grade: String?,
    val score: Int?,
    val date: String?
)

// CLI feature 3: dirtiest restaurants in a borough
data class BoroughWorst(
    val dba: String,
    val cuisine: String?,
    @SerializedName("avg_score") val avgScore: Double,
    val inspections: Int
)

// CLI feature 4: grade distribution by cuisine
data class CuisineGrade(
    val cuisine: String,
    val a: Int,
    val b: Int,
    val c: Int,
    @SerializedName("pct_a") val pctA: Double
)

// CLI feature 7: data-quality dashboard
data class MissingValue(
    @SerializedName("field") val fieldName: String,
    val missing: Int,
    val total: Int
)

data class MatchAudit(
    @SerializedName("match_method") val matchMethod: String,
    val links: Int,
    @SerializedName("avg_similarity") val avgSimilarity: Double
)

data class DataQuality(
    @SerializedName("missing_values") val missingValues: List<MissingValue>,
    @SerializedName("match_audit") val matchAudit: List<MatchAudit>
)

data class CriticalViolation(
    val code: String,
    val description: String,
    val occurrences: Int,
    @SerializedName("restaurants_affected") val restaurantsAffected: Int
)

interface ApiService {
    @GET("restaurants")
    suspend fun search(@Query("q") query: String): List<RestaurantHit>

    @GET("restaurants/{camis}")
    suspend fun detail(@Path("camis") camis: Long): RestaurantDetail

    // null parameters are omitted from the request by Retrofit,
    // so an empty filter simply doesn't constrain the query
    @GET("restaurants/find")
    suspend fun find(
        @Query("street") street: String? = null,
        @Query("boro") boro: String? = null,
        @Query("cuisine") cuisine: String? = null,
        @Query("grade") grade: String? = null,
        @Query("max_score") maxScore: String? = null
    ): List<FindResult>

    @GET("restaurants/map")
    suspend fun mapPoints(): List<MapPoint>

    @GET("boroughs/worst")
    suspend fun worstInBorough(@Query("boro") boro: String): List<BoroughWorst>

    @GET("cuisines/grades")
    suspend fun cuisineGrades(): List<CuisineGrade>

    @GET("quality")
    suspend fun dataQuality(): DataQuality

    @GET("outdoor/comparison")
    suspend fun outdoorComparison(): List<Segment>

    @GET("violations/critical")
    suspend fun criticalViolations(): List<CriticalViolation>
}

object Api {
    val service: ApiService by lazy {
        Retrofit.Builder()
            .baseUrl(BASE_URL)
            .addConverterFactory(GsonConverterFactory.create())
            .build()
            .create(ApiService::class.java)
    }
}
